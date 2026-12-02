"""
Mocap -> people clip library. Retargets real human capture (CMU, 100STYLE, ACCAD BVH) onto the shared
MPFB `game_engine` skeleton (Data/People/rig_spec.json, from Tools/People/rig_spec.py), cleans it the
way an animator would, and writes one FBX per clip for UE 5.8 Interchange (UAnimSequence on the one
people USkeleton), Data/People/anims.json and a preview strip per clip.

    python3 Tools/People/run_blender.py Tools/People/retarget.py -- [--clips walk,idle|all]
            [--defs Tools/People/anim_clips.json] [--no-render] [--no-export]
    python3 Tools/People/run_blender.py Tools/People/retarget.py -- --overview <bvh> [--every 0.5]
            [--start s] [--end s]          # a time-labelled strip of a raw take, for choosing trims

THE METHOD (rest-pose independent; the three sources have three different rest poses, ACCAD's is not
even standing):
  1. BVH -> world joint frames G_j(t) and positions (own parser, metres, Z up, cm/inch detected).
  2. Semantic segment frames. For each body segment k (pelvis, chest, head, clavicle, upper arm,
     forearm, hand, thigh, calf, foot, toes) the frame is F_k(t) = frame(primary(t), G_d(t) s_k):
     the primary axis is the measured joint-to-joint direction (bone directions are reproduced
     exactly), the secondary (twist) axis is a constant vector s_k in the driving joint's frame,
     calibrated as the clip's weighted mean of a semantic vector: the elbow/knee hinge normal
     (weighted by bend), the shoulder line, the trunk up. Feet and toes are calibrated on the
     frames where that foot is flat on the floor, so "flat in the capture" is "flat on the target"
     whatever the source's ankle-to-ball slope.
  3. The target rest frames F0_k come from the reference rig with the same definitions; the target
     world rotation is W_b = F_k F0_k^T Rest_b. Spine_01/02 and neck_01 take slerped deltas between
     pelvis, chest and head; fingers get a relaxed (or gripping) curl.
  4. The pelvis follows the source hip centre scaled by the leg-length ratio.
  5. Trim, or make a loop: best matching start/end pose in a search window, heading drift
     straightened, root made a straight constant-speed line, a cross-fade from the frames before
     the loop start into the loop end, resampled to exactly N frames at 30 fps (frame N == frame 0).
  6. Foot contact (heel / ball / toe-tip height + speed, cleaned), then foot lock: the pivot (heel
     during heel strike, ball through stance and push-off, toe tip at toe-off) is pinned where it
     landed, ground height enforced, the drift blended out in the swing; pelvis lowered where a
     locked foot would over-extend the leg; analytic two-bone leg IK with soft extension (no knee
     pops) and the knee kept in its original plane. Loops are locked on three back-to-back copies
     so the seam is consistent.
  7. Root motion on the Root bone: a straight constant-speed line for locomotion loops (speed in
     m/s stored), fixed at the origin for one-shots (their travel stored).
  8. FBX per clip (armature only, same settings as the bodies, see rig_spec.json "export"); the
     export is re-imported and compared with the solver's joint positions.
  9. Crit round 2 layers, after the lock and the root (hands and arms only, the feet untouched):
     a relaxed curled hand on every clip and slow finger life; props (anim_clips.json "props"):
     the prop is placed in a body frame, on the ground, on a whirl, a rope line or a cane path, the
     hands are IK'd onto it (two-bone arm IK, clavicle assist, the grip axis laid along the prop)
     and its per-frame transform goes to anims.json (root space) with the hand_l/r_prop sockets;
     arm placements (side, chest, head, mouth, thigh), palm-down points, head pitch, aim-offset
     poses (aim_from). Before the lock: chains of trims, warps/reverse, sway scaling, braced
     stances, end_into a clip's first frame; after it: buttocks-first buckling, feet kept low,
     impact bounce and head whip, reduced heel kick. pin_cap holds a pivot or a blended foot.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
DL = os.path.join(ROOT, "Data", "Downloads", "People")
PEOPLE = os.path.join(ROOT, "Data", "People")
FPS = 30

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--clips", default="all")
ap.add_argument("--defs", default=os.path.join(HERE, "anim_clips.json"))
ap.add_argument("--no-render", action="store_true")
ap.add_argument("--no-export", action="store_true")
ap.add_argument("--overview", default=None)
ap.add_argument("--every", type=float, default=0.5)
ap.add_argument("--start", type=float, default=None)
ap.add_argument("--end", type=float, default=None)
ap.add_argument("--out", default=None)
ARGS = ap.parse_args(argv)

SPEC = json.load(open(os.path.join(PEOPLE, "rig_spec.json")))
BN = SPEC["bone_order"]
BI = {n: i for i, n in enumerate(BN)}
NB = len(BN)
PAR = np.array([BI[SPEC["bones"][n]["parent"]] if SPEC["bones"][n]["parent"] else -1 for n in BN])
BREST = np.array([SPEC["bones"][n]["roll_matrix"] for n in BN])          # (B,4,4) armature-space rest
RREST = BREST[:, :3, :3]
HREST = np.array([SPEC["bones"][n]["head"] for n in BN])
TREST = np.array([SPEC["bones"][n]["tail"] for n in BN])


def log(*a):
    print("[rt]", *a, flush=True)


# =============================================================================================
# math (batched numpy; rotation matrices act on column vectors)
# =============================================================================================
def nrm(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def frame(p, s):
    """Orthonormal frame, columns (primary, secondary-orthogonalised, primary x secondary)."""
    p = nrm(p)
    s = nrm(s - (s * p).sum(-1, keepdims=True) * p)
    return np.stack([p, s, np.cross(p, s)], axis=-1)


def skew(v):
    z = np.zeros(v.shape[:-1])
    return np.stack([np.stack([z, -v[..., 2], v[..., 1]], -1),
                     np.stack([v[..., 2], z, -v[..., 0]], -1),
                     np.stack([-v[..., 1], v[..., 0], z], -1)], -2)


def rot_between(a, b):
    """Minimal rotation taking direction a to direction b (batched)."""
    a, b = nrm(a), nrm(b)
    v = np.cross(a, b)
    c = (a * b).sum(-1)
    K = skew(v)
    f = 1.0 / np.maximum(1.0 + c, 1e-6)
    I = np.broadcast_to(np.eye(3), K.shape)
    return I + K + K @ K * f[..., None, None]


def axis_angle(axis, ang):
    axis = nrm(np.asarray(axis, float))
    ang = np.asarray(ang, float)
    K = skew(axis)
    s, c = np.sin(ang)[..., None, None], np.cos(ang)[..., None, None]
    I = np.broadcast_to(np.eye(3), K.shape)
    return I + s * K + (1 - c) * (K @ K)


def rotz(a):
    a = np.asarray(a, float)
    c, s = np.cos(a), np.sin(a)
    o, z = np.ones_like(a), np.zeros_like(a)
    return np.stack([np.stack([c, -s, z], -1), np.stack([s, c, z], -1), np.stack([z, z, o], -1)], -2)


def m2q(M):
    """Rotation matrices (...,3,3) -> unit quaternions (...,4) w,x,y,z."""
    M = np.asarray(M)
    sh = M.shape[:-2]
    M = M.reshape(-1, 3, 3)
    q = np.zeros((M.shape[0], 4))
    tr = M[:, 0, 0] + M[:, 1, 1] + M[:, 2, 2]
    for i in range(M.shape[0]):
        m = M[i]
        if tr[i] > 0:
            s = math.sqrt(tr[i] + 1.0) * 2
            q[i] = (0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s)
        elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
            s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
            q[i] = ((m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s)
        elif m[1, 1] > m[2, 2]:
            s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
            q[i] = ((m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s)
        else:
            s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
            q[i] = ((m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s)
    return nrm(q).reshape(sh + (4,))


def q2m(q):
    q = nrm(np.asarray(q, float))
    w, x, y, z = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def qslerp(q0, q1, t):
    q0, q1 = nrm(q0), nrm(q1)
    d = (q0 * q1).sum(-1, keepdims=True)
    q1 = np.where(d < 0, -q1, q1)
    d = np.abs(d)
    t = np.asarray(t, float)[..., None] if np.ndim(t) else t
    th = np.arccos(np.clip(d, -1, 1))
    s = np.sin(th)
    small = s < 1e-6
    a = np.where(small, 1 - t, np.sin((1 - t) * th) / np.where(small, 1, s))
    b = np.where(small, t, np.sin(t * th) / np.where(small, 1, s))
    return nrm(a * q0 + b * q1)


def mslerp(A, B, t):
    return q2m(qslerp(m2q(A), m2q(B), t))


def qcont(q, axis=0):
    """Sign continuity along time (axis 0)."""
    q = q.copy()
    for i in range(1, q.shape[0]):
        flip = (q[i] * q[i - 1]).sum(-1) < 0
        q[i][flip] *= -1
    return q


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def gauss_smooth(x, sigma, axis=0, wrap=False):
    if sigma <= 0:
        return x
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    x = np.moveaxis(np.asarray(x, float), axis, 0)
    n = x.shape[0]
    idx = np.arange(n)[:, None] + np.arange(-r, r + 1)[None, :]
    idx = idx % n if wrap else np.clip(idx, 0, n - 1)
    y = np.tensordot(k, x[idx].swapaxes(0, 1), axes=(0, 0)) if x.ndim > 1 else (x[idx] * k).sum(1)
    return np.moveaxis(y, 0, axis)


# =============================================================================================
# BVH
# =============================================================================================
class BVH:
    pass


def parse_bvh(path):
    toks = open(path, errors="replace").read().split()
    b = BVH()
    b.names, b.parents, b.offsets, b.chans, b.ends = [], [], [], [], {}
    stack, pending, i = [], None, 0
    while toks[i] != "MOTION":
        t = toks[i]
        if t in ("ROOT", "JOINT"):
            b.names.append(toks[i + 1])
            b.parents.append(stack[-1] if stack else -1)
            b.offsets.append([0.0, 0.0, 0.0])
            b.chans.append([])
            pending = len(b.names) - 1
            i += 2
        elif t == "End":
            assert toks[i + 2] == "{" and toks[i + 3] == "OFFSET"
            b.ends[stack[-1]] = [float(x) for x in toks[i + 4:i + 7]]
            i += 8
        elif t == "{":
            stack.append(pending)
            i += 1
        elif t == "}":
            stack.pop()
            i += 1
        elif t == "OFFSET":
            b.offsets[pending] = [float(x) for x in toks[i + 1:i + 4]]
            i += 4
        elif t == "CHANNELS":
            n = int(toks[i + 1])
            b.chans[pending] = toks[i + 2:i + 2 + n]
            i += 2 + n
        else:
            i += 1
    i += 1
    assert toks[i] == "Frames:"
    nf = int(toks[i + 1])
    assert toks[i + 2] == "Frame" and toks[i + 3] == "Time:"
    b.dt = float(toks[i + 4])
    nc = sum(len(c) for c in b.chans)
    data = np.array(toks[i + 5:i + 5 + nf * nc], dtype=float)
    nf = len(data) // nc
    b.data = data[:nf * nc].reshape(nf, nc)
    b.offsets = np.array(b.offsets)
    return b


def bvh_scale(b):
    """cm (CMU-converted, 100STYLE) or inches (ACCAD): judge by the two biggest leg offsets."""
    ys = sorted(np.linalg.norm(b.offsets, axis=1))
    leg = ys[-1] + ys[-2]
    if leg > 60:
        return 0.01
    if leg > 25:
        return 0.0254
    return 1.0


A_YUP = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)     # BVH Y-up -> Blender Z-up


def bvh_fk(b, scale):
    F, J = b.data.shape[0], len(b.names)
    G = np.zeros((F, J, 3, 3))
    P = np.zeros((F, J, 3))
    col = 0
    for j in range(J):
        R = np.broadcast_to(np.eye(3), (F, 3, 3)).copy()
        tr = None
        for c in b.chans[j]:
            v = b.data[:, col]
            col += 1
            ax = c[0].upper()
            if c.lower().endswith("position"):
                if tr is None:
                    tr = np.zeros((F, 3))
                tr[:, "XYZ".index(ax)] = v * scale
            else:
                R = R @ axis_angle(np.eye(3)["XYZ".index(ax)], np.radians(v))
        p = b.parents[j]
        off = b.offsets[j] * scale
        if p < 0:
            G[:, j] = R
            P[:, j] = tr if tr is not None else off
        else:
            G[:, j] = G[:, p] @ R
            if tr is None:
                P[:, j] = P[:, p] + np.einsum("fij,j->fi", G[:, p], off)
            else:
                P[:, j] = P[:, p] + np.einsum("fij,fj->fi", G[:, p], tr)
    E = {j: P[:, j] + np.einsum("fij,j->fi", G[:, j], np.array(o) * scale) for j, o in b.ends.items()}
    G = np.einsum("ij,fkjl->fkil", A_YUP, G)
    P = P @ A_YUP.T
    E = {j: e @ A_YUP.T for j, e in E.items()}
    return G, P, E


# Semantic joints per source skeleton. "end:X" = X's end site.
SRC = {
    "cmu": dict(hips="root", hip=("lfemur", "rfemur"), knee=("ltibia", "rtibia"), ankle=("lfoot", "rfoot"),
                toe=("ltoes", "rtoes"), toe_end=("end:ltoes", "end:rtoes"), chest="thorax", neck="lowerneck",
                head="head", head_end="end:head", clav=("lclavicle", "rclavicle"), sho=("lhumerus", "rhumerus"),
                elb=("lradius", "rradius"), wrist=("lhand", "rhand"), fore_drv=("lwrist", "rwrist"),
                hand_drv=("lhand", "rhand"), hand_end=("end:lfingers", "end:rfingers")),
    "s100": dict(hips="Hips", hip=("LeftHip", "RightHip"), knee=("LeftKnee", "RightKnee"),
                 ankle=("LeftAnkle", "RightAnkle"), toe=("LeftToe", "RightToe"),
                 toe_end=("end:LeftToe", "end:RightToe"), chest="Chest4", neck="Neck", head="Head",
                 head_end="end:Head", clav=("LeftCollar", "RightCollar"), sho=("LeftShoulder", "RightShoulder"),
                 elb=("LeftElbow", "RightElbow"), wrist=("LeftWrist", "RightWrist"),
                 fore_drv=("LeftElbow", "RightElbow"), hand_drv=("LeftWrist", "RightWrist"),
                 hand_end=("end:LeftWrist", "end:RightWrist")),
    "accad": dict(hips="Hips", hip=("LeftUpLeg", "RightUpLeg"), knee=("LeftLeg", "RightLeg"),
                  ankle=("LeftFoot", "RightFoot"), toe=("LeftToeBase", "RightToeBase"),
                  toe_end=("end:LeftToeBase", "end:RightToeBase"), chest="Spine1", neck="Neck", head="Head",
                  head_end="end:Head", clav=("LeftShoulder", "RightShoulder"), sho=("LeftArm", "RightArm"),
                  elb=("LeftForeArm", "RightForeArm"), wrist=("LeftHand", "RightHand"),
                  fore_drv=("LeftForeArm", "RightForeArm"), hand_drv=("LeftHand", "RightHand"),
                  hand_end=("end:LeftHand", "end:RightHand")),
}


def src_kind(b):
    n = set(b.names)
    if "lfemur" in n:
        return "cmu"
    if "Chest4" in n:
        return "s100"
    if "LeftUpLeg" in n:
        return "accad"
    raise ValueError("unknown skeleton: " + " ".join(b.names[:8]))


class Source:
    """A BVH take in world space with semantic accessors."""

    def __init__(self, path):
        self.path = path
        b = parse_bvh(path)
        self.kind = src_kind(b)
        self.fps = 1.0 / b.dt
        self.scale = bvh_scale(b)
        self.G, self.P, self.E = bvh_fk(b, self.scale)
        self.idx = {n: i for i, n in enumerate(b.names)}
        self.m = SRC[self.kind]
        self.n = self.G.shape[0]

    def pos(self, key, side=None):
        n = self.m[key]
        if isinstance(n, tuple):
            n = n[0 if side == "l" else 1]
        if n.startswith("end:"):
            return self.E[self.idx[n[4:]]]
        return self.P[:, self.idx[n]]

    def rot(self, key, side=None):
        n = self.m[key]
        if isinstance(n, tuple):
            n = n[0 if side == "l" else 1]
        return self.G[:, self.idx[n]]


# =============================================================================================
# the target rig (rest)
# =============================================================================================
def H(n):
    return HREST[BI[n]]


def T(n):
    return TREST[BI[n]]


TGT_FWD = np.array([0.0, -1.0, 0.0])
TGT_BACK = -TGT_FWD
UP = np.array([0.0, 0.0, 1.0])
HIPMID0 = (H("thigh_l") + H("thigh_r")) / 2


def tgt_hinge(upper, lower, fallback):
    n = np.cross(upper, lower)
    if np.linalg.norm(n) < 0.05 * np.linalg.norm(upper) * np.linalg.norm(lower):
        n = fallback
    return nrm(n)


def target_rest_frames():
    F0 = {}
    F0["pelvis"] = frame(H("thigh_l") - H("thigh_r"), H("neck_01") - HIPMID0)
    F0["chest"] = frame(H("neck_01") - H("spine_03"), H("upperarm_l") - H("upperarm_r"))
    F0["head"] = frame(T("head") - H("head"), np.array([1.0, 0, 0]))
    for s in ("l", "r"):
        F0["clav_" + s] = frame(H("upperarm_" + s) - H("clavicle_" + s), H("neck_01") - H("spine_03"))
        up_, lo_ = H("lowerarm_" + s) - H("upperarm_" + s), H("hand_" + s) - H("lowerarm_" + s)
        n_arm = tgt_hinge(up_, lo_, np.cross(up_, TGT_FWD))
        F0["upperarm_" + s] = frame(up_, n_arm)
        F0["lowerarm_" + s] = frame(lo_, n_arm)
        F0["hand_" + s] = frame(T("middle_03_" + s) - H("hand_" + s), n_arm)
        th, ca = H("calf_" + s) - H("thigh_" + s), H("foot_" + s) - H("calf_" + s)
        F0["thigh_" + s] = frame(th, np.cross(th, TGT_BACK))
        F0["calf_" + s] = frame(ca, np.cross(ca, TGT_BACK))
        F0["foot_" + s] = frame(TGT_FWD, UP)        # the reference foot stands flat at rest
        F0["ball_" + s] = frame(TGT_FWD, UP)
    return F0


F0 = target_rest_frames()
SEG_BONE = {"pelvis": "pelvis", "chest": "spine_03", "head": "head"}
for _s in ("l", "r"):
    SEG_BONE.update({f"upperarm_{_s}": f"upperarm_{_s}",
                     f"lowerarm_{_s}": f"lowerarm_{_s}", f"hand_{_s}": f"hand_{_s}", f"thigh_{_s}": f"thigh_{_s}",
                     f"calf_{_s}": f"calf_{_s}", f"foot_{_s}": f"foot_{_s}", f"ball_{_s}": f"ball_{_s}"})
L_THIGH = {s: float(np.linalg.norm(H("calf_" + s) - H("thigh_" + s))) for s in ("l", "r")}
L_CALF = {s: float(np.linalg.norm(H("foot_" + s) - H("calf_" + s))) for s in ("l", "r")}
FC = SPEC["foot_contact"]
GROUND0 = SPEC["ground_z"]


def finger_curl(grip):
    """Rest-space rotation (world delta relative to the hand) for every finger bone: a relaxed
    hand (or a grip), each joint bent toward the palm about its own knuckle axis."""
    if grip in HAND_SHAPES and HAND_SHAPES[grip] is not None:
        return finger_curl_custom(HAND_SHAPES[grip])
    return finger_curl_custom(HAND_SHAPES["relaxed2"])


def _finger_curl_v1(grip):
    out = {}
    curls = {"relaxed": {"thumb": (8, 10, 8), "index": (12, 18, 10), "middle": (16, 24, 12), "ring": (20, 28, 14),
                         "pinky": (24, 32, 16)},
             "grip": {"thumb": (20, 25, 25), "index": (55, 75, 40), "middle": (60, 80, 40), "ring": (62, 82, 40),
                      "pinky": (65, 85, 40)}}[grip]
    for s in ("l", "r"):
        hand = H("hand_" + s)
        side = 1 if s == "l" else -1
        across = H("index_01_" + s) - H("pinky_01_" + s)
        along = H("middle_01_" + s) - hand
        pn = nrm(np.cross(along, across))
        # the palm faces the body (medially) and down in the reference A-pose
        if (pn @ np.array([-side, 0, -0.6])) < 0:
            pn = -pn
        for f in ("thumb", "index", "middle", "ring", "pinky"):
            Dprev = np.eye(3)
            for k in range(3):
                n = f"{f}_0{k + 1}_{s}"
                d = Dprev @ (T(n) - H(n))
                if f == "thumb":
                    ax = nrm(np.cross(d, nrm(along)))     # the thumb folds across the palm
                else:
                    ax = nrm(np.cross(d, pn))
                Dk = axis_angle(ax, math.radians(curls[f][k])) @ Dprev
                out[n] = Dk
                Dprev = Dk
    return out


# =============================================================================================
# retarget a whole take -> target world deltas D (F,B,3,3) and pelvis head positions (F,3)
# =============================================================================================
def calib(Gd, vec_world, w=None):
    loc = np.einsum("tji,tj->ti", Gd, nrm(vec_world))
    if w is None:
        w = np.ones(len(loc))
    return nrm((loc * w[:, None]).sum(0))


def flat_frames(src, side):
    """Frames where this foot stands flat: ankle and toe both near their floor, foot slow."""
    an, to = src.pos("ankle", side), src.pos("toe", side)
    te = src.pos("toe_end", side)
    low = np.minimum(np.minimum(an[:, 2], to[:, 2]), te[:, 2])
    floor = np.percentile(low, 3)
    sp = np.zeros(src.n)
    sp[1:] = np.linalg.norm(np.diff(to[:, :2], axis=0), axis=1) * src.fps
    an_rel, to_rel = an[:, 2] - floor, to[:, 2] - floor
    an_min, to_min = np.percentile(an_rel, 3), np.percentile(to_rel, 3)
    stance = (an_rel < an_min + 0.03) & (to_rel < to_min + 0.02) & (sp < 0.15)
    if stance.sum() < 5:
        stance = (an_rel < np.percentile(an_rel, 15)) & (to_rel < np.percentile(to_rel, 30))
    # the foot's pitch in stance: heel strike is toe-up, heel-off toe-down, the flat middle of the
    # stance is the most common value; keep the frames near the median pitch
    d = to - an
    pitch = np.degrees(np.arctan2(d[:, 2], np.linalg.norm(d[:, :2], axis=1)))
    med = np.median(pitch[stance])
    ok = stance & (np.abs(pitch - med) < 2.0)
    if ok.sum() < 3:
        ok = stance
    return ok


def retarget_take(src, grip="relaxed"):
    F = src.n
    S = {}
    Fr = {}
    # pelvis: primary the hip line, secondary the trunk up
    lh, rh = src.pos("hip", "l"), src.pos("hip", "r")
    hipmid = (lh + rh) / 2
    neck = src.pos("neck")
    Gh = src.rot("hips")
    s = calib(Gh, neck - hipmid)
    Fr["pelvis"] = frame(lh - rh, np.einsum("tij,j->ti", Gh, s))
    # chest: primary chest->neck, secondary the shoulder line
    Gc = src.rot("chest")
    chest = src.pos("chest")
    shl = src.pos("sho", "l") - src.pos("sho", "r")
    s = calib(Gc, shl)
    lat_chest = np.einsum("tij,j->ti", Gc, s)
    Fr["chest"] = frame(neck - chest, lat_chest)
    # head: primary head->top, twist calibrated against the chest's lateral axis
    Gk = src.rot("head")
    s = calib(Gk, lat_chest)
    Fr["head"] = frame(src.pos("head_end") - src.pos("head"), np.einsum("tij,j->ti", Gk, s))
    up_chest = nrm(neck - chest)
    for sd in ("l", "r"):
        cl, sh, el, wr = src.pos("clav", sd), src.pos("sho", sd), src.pos("elb", sd), src.pos("wrist", sd)
        # clavicle: joint placement differs too much between skeletons (CMU's starts at the neck
        # base and slopes up) to copy its direction; copy its rotation relative to the chest, away
        # from its own neutral (the frames where that arm hangs), onto the target's rest clavicle.
        Gcl = src.rot("clav", sd)
        rel = np.einsum("tji,tjk->tik", Fr["chest"], Gcl)
        arm_dir = nrm(el - sh)
        hang = (arm_dir * -nrm(neck - chest)).sum(1)
        neutral = hang > math.cos(math.radians(35))
        if neutral.sum() < 10:
            neutral = hang >= np.percentile(hang, 80)
        qn = m2q(rel[neutral])
        qn = np.where((qn @ qn[0])[:, None] < 0, -qn, qn)
        rel0 = q2m(nrm(qn.mean(0)))
        S["clav_rel_" + sd] = rel @ rel0.T
        up_, lo_ = el - sh, wr - el
        n = np.cross(up_, lo_)
        w = np.clip(np.linalg.norm(n, axis=1) / (np.linalg.norm(up_, axis=1) * np.linalg.norm(lo_, axis=1)) - 0.09, 0, None)
        if w.sum() < 1e-3:
            w = np.ones(F)
        Gu, Gf, Ga = src.rot("sho", sd), src.rot("fore_drv", sd), src.rot("hand_drv", sd)
        Fr["upperarm_" + sd] = frame(up_, np.einsum("tij,j->ti", Gu, calib(Gu, n, w)))
        Fr["lowerarm_" + sd] = frame(lo_, np.einsum("tij,j->ti", Gf, calib(Gf, n, w)))
        Fr["hand_" + sd] = frame(src.pos("hand_end", sd) - wr, np.einsum("tij,j->ti", Ga, calib(Ga, n, w)))
        hp, kn, an = src.pos("hip", sd), src.pos("knee", sd), src.pos("ankle", sd)
        th, ca = kn - hp, an - kn
        n = np.cross(th, ca)
        w = np.clip(np.linalg.norm(n, axis=1) / (np.linalg.norm(th, axis=1) * np.linalg.norm(ca, axis=1)) - 0.09, 0, None)
        if w.sum() < 1e-3:
            w = np.ones(F)
        Gt, Gs = src.rot("hip", sd), src.rot("knee", sd)
        Fr["thigh_" + sd] = frame(th, np.einsum("tij,j->ti", Gt, calib(Gt, n, w)))
        Fr["calf_" + sd] = frame(ca, np.einsum("tij,j->ti", Gs, calib(Gs, n, w)))
        # feet and toes: calibrated on this foot's flat frames
        ok = flat_frames(src, sd)
        to, te = src.pos("toe", sd), src.pos("toe_end", sd)
        fwd_h = (to - an) * np.array([1, 1, 0])
        Gf_, Gt_ = src.rot("ankle", sd), src.rot("toe", sd)
        upv = np.broadcast_to(UP, (F, 3))
        Cf = frame(calib(Gf_[ok], fwd_h[ok]), calib(Gf_[ok], upv[ok]))
        Ct = frame(calib(Gt_[ok], fwd_h[ok]), calib(Gt_[ok], upv[ok]))
        Fr["foot_" + sd] = Gf_ @ Cf
        Fr["ball_" + sd] = Gt_ @ Ct
        S["flat_" + sd] = int(ok.sum())
    D = np.zeros((F, NB, 3, 3))
    D[:] = np.eye(3)
    for k, b in SEG_BONE.items():
        D[:, BI[b]] = Fr[k] @ F0[k].T
    Dp, Dc, Dh = D[:, BI["pelvis"]], D[:, BI["spine_03"]], D[:, BI["head"]]
    for sd in ("l", "r"):
        X = S.pop("clav_rel_" + sd)
        D[:, BI["clavicle_" + sd]] = Dc @ (F0["chest"] @ X @ F0["chest"].T)
    qp, qc, qh = m2q(Dp), m2q(Dc), m2q(Dh)
    D[:, BI["spine_01"]] = q2m(qslerp(qp, qc, 0.36))
    D[:, BI["spine_02"]] = q2m(qslerp(qp, qc, 0.7))
    D[:, BI["neck_01"]] = q2m(qslerp(qc, qh, 0.45))
    curl = finger_curl(grip)
    for s in ("l", "r"):
        Dhand = D[:, BI["hand_" + s]]
        for n, Dr in curl.items():
            if n.endswith("_" + s):
                D[:, BI[n]] = Dhand @ Dr
    # pelvis: hip centre scaled by the leg-length ratio
    src_leg = np.median(np.linalg.norm(src.pos("knee", "l") - src.pos("hip", "l"), axis=1)
                        + np.linalg.norm(src.pos("ankle", "l") - src.pos("knee", "l"), axis=1))
    k = (L_THIGH["l"] + L_CALF["l"]) / src_leg
    feet_low = np.minimum.reduce([src.pos(p, s)[:, 2] for p in ("ankle", "toe", "toe_end") for s in ("l", "r")])
    gsrc = np.percentile(feet_low, 2)
    hm = hipmid.copy()
    hm[:, 2] -= gsrc
    hm *= k
    pel = hm - np.einsum("tij,j->ti", D[:, BI["pelvis"]], HIPMID0 - H("pelvis"))
    S.update(kind=src.kind, fps=src.fps, scale_to_target=float(k), src_leg_m=float(src_leg), frames=F)
    return {"D": D, "pel": pel, "fps": src.fps, "stats": S}


# =============================================================================================
# forward kinematics of the target
# =============================================================================================
def level_gaze(M, target_deg):
    """Shift the head (and half as much the neck) so the clip's mean head pitch, measured forward
    of vertical in the body's heading frame, is target_deg. Mocap actors look at the floor."""
    D = M["D"]
    yaw = heading(D)
    fwd = np.stack([np.sin(yaw), -np.cos(yaw), 0 * yaw], 1)
    up_head = nrm(T("head") - H("head"))
    u = np.einsum("tij,j->ti", D[:, BI["head"]], up_head)
    cur = np.degrees(np.arctan2((u * fwd).sum(1), u[:, 2])).mean()
    corr = math.radians(target_deg - cur)
    lat = np.einsum("tij,j->ti", D[:, BI["spine_03"]], np.array([1.0, 0, 0]))
    # a positive rotation about the figure's left axis (+X at rest) tips the head forward
    for b, f in (("neck_01", 0.4), ("head", 1.0)):
        R = axis_angle(lat, np.full(len(lat), corr * f))
        D[:, BI[b]] = R @ D[:, BI[b]]
    M["stats"]["gaze_corr_deg"] = round(math.degrees(corr), 1)
    return M


def fk(D, pel, root_pos, root_yaw):
    """World joint positions P (F,B,3) from deltas D. Root bone: root_pos/root_yaw; pelvis: pel."""
    F = D.shape[0]
    P = np.zeros((F, NB, 3))
    for b in range(NB):
        n = BN[b]
        if n == "Root":
            P[:, b] = root_pos
        elif n == "pelvis":
            P[:, b] = pel
        else:
            p = PAR[b]
            P[:, b] = P[:, p] + np.einsum("tij,j->ti", D[:, p], HREST[b] - HREST[p])
    return P


def contact_points(D, P, s):
    """World heel / ball / toe-tip contact points of foot s."""
    fb, bb = BI["foot_" + s], BI["ball_" + s]
    heel = P[:, fb] + np.einsum("tij,j->ti", D[:, fb], np.array(FC[s]["heel"]) - H("foot_" + s))
    ball = P[:, bb] + np.einsum("tij,j->ti", D[:, bb], np.array(FC[s]["ball"]) - H("ball_" + s))
    toe = P[:, bb] + np.einsum("tij,j->ti", D[:, bb], np.array(FC[s]["toe"]) - H("ball_" + s))
    return heel, ball, toe


def heading(D):
    """Facing yaw per frame from the pelvis and chest lateral axes (0 = facing -Y)."""
    lat = np.einsum("tij,j->ti", D[:, BI["pelvis"]], np.array([1.0, 0, 0])) + \
        np.einsum("tij,j->ti", D[:, BI["spine_03"]], np.array([1.0, 0, 0]))
    return np.unwrap(np.arctan2(lat[:, 1], lat[:, 0]))


# =============================================================================================
# motion container ops
# =============================================================================================
def resample(M, t_src):
    """Sample motion M at fractional source frames t_src."""
    D, pel = M["D"], M["pel"]
    n = D.shape[0]
    t = np.clip(np.asarray(t_src, float), 0, n - 1)
    i0 = np.floor(t).astype(int)
    i1 = np.minimum(i0 + 1, n - 1)
    f = t - i0
    q = m2q(D)
    q0, q1 = q[i0], q[i1]
    fq = np.broadcast_to(f[:, None], q0.shape[:2])
    qq = qslerp(q0, q1, fq)
    out = dict(M)
    out["D"] = q2m(qq)
    out["pel"] = pel[i0] * (1 - f)[:, None] + pel[i1] * f[:, None]
    return out


def rotate_about_z(M, ang, pivot):
    """Rotate the whole motion about the vertical through pivot (ang scalar or per frame)."""
    R = rotz(np.broadcast_to(ang, (M["D"].shape[0],)))
    M = dict(M)
    M["D"] = np.einsum("tij,tbjk->tbik", R, M["D"])
    pv = np.array([pivot[0], pivot[1], 0.0])
    M["pel"] = np.einsum("tij,tj->ti", R, M["pel"] - pv) + pv
    return M


def pose_features(M):
    """Per-frame pose descriptor in the body's own heading frame, for loop matching."""
    D, pel = M["D"], M["pel"]
    F = D.shape[0]
    P = fk(D, pel, np.zeros((F, 3)), np.zeros(F))
    yaw = heading(D)
    R = rotz(-yaw)
    keys = [BI[k] for k in ("foot_l", "foot_r", "calf_l", "calf_r", "hand_l", "hand_r", "lowerarm_l",
                            "lowerarm_r", "head", "ball_l", "ball_r")]
    rel = P[:, keys] - np.concatenate([pel[:, :2], np.zeros((F, 1))], 1)[:, None]
    rel = np.einsum("tij,tkj->tki", R, rel)
    vel = np.gradient(rel, axis=0) * M["fps"] * 0.12
    pz = pel[:, 2:3]
    return np.concatenate([rel.reshape(F, -1), vel.reshape(F, -1), pz], 1)


def find_loop(M, a, b, lmin, lmax, pre):
    fps = M["fps"]
    f = pose_features(M)
    ys = gauss_smooth(heading(M["D"]), 0.4 * fps)       # heading without the gait's own sway
    s0 = max(int(a * fps), pre)
    s1 = int(b * fps)
    best = (1e9, None, None)
    for s in range(s0, s1):
        es = np.arange(s + int(lmin * fps), min(s + int(lmax * fps), s1) + 1)
        if len(es) == 0:
            continue
        d = np.linalg.norm(f[es] - f[s], axis=1)
        # prefer straight stretches: penalise the net turn and the bend of the path in the window
        turn = np.abs(ys[es] - ys[s])
        seg = ys[s:es[-1] + 1]
        cm = np.maximum.accumulate(np.abs(seg - seg[0]))[es - s]
        d = d + 0.8 * turn + 0.4 * np.maximum(cm - turn, 0)
        # mild preference for longer loops (more cycles read less mechanical in a crowd)
        d = d * (1 - 0.04 * (es - s) / (lmax * fps))
        j = int(np.argmin(d))
        if d[j] < best[0]:
            best = (float(d[j]), s, int(es[j]))
    return best


def make_loop(M, a, b, lmin, lmax, xfade_s=0.35, straight=True):
    fps = M["fps"]
    pre = int(xfade_s * fps) + 2
    err, s, e = find_loop(M, a, b, lmin, lmax, pre)
    if s is None:
        raise RuntimeError("no loop window")
    log(f"loop window {s / fps:.3f}-{e / fps:.3f} s ({(e - s) / fps:.3f} s), match {err:.3f}")
    # work on [s-pre, e]
    lo = s - pre
    W = {"D": M["D"][lo:e + 1].copy(), "pel": M["pel"][lo:e + 1].copy(), "fps": fps}
    S, E = pre, e - lo
    yaw = heading(W["D"])
    if straight:
        dpsi = yaw[E] - yaw[S]
        ramp = (np.arange(len(yaw)) - S) / (E - S) * dpsi
        piv = W["pel"][S]
        W = rotate_about_z(W, -ramp, piv)
    # root line from S to E; a clip that barely travels is an in-place loop (root still), so a
    # foot planted throughout stays planted across the seam
    p0, p1 = W["pel"][S, :2].copy(), W["pel"][E, :2].copy()
    if np.linalg.norm(p1 - p0) / ((E - S) / fps) < 0.15:
        p1 = p0.copy()
    tt = (np.arange(len(yaw)) - S) / (E - S)
    root = p0[None] + tt[:, None] * (p1 - p0)[None]
    rel = W["pel"].copy()
    rel[:, :2] -= root
    # cross-fade the last K frames toward the pre-roll (the poses that really lead into frame S)
    K = pre - 2
    q = m2q(W["D"])
    for i in range(E - K, E + 1):
        w = smoothstep((i - (E - K)) / K)
        j = i - (E - S)
        q[i] = qslerp(q[i], q[j], np.full(q.shape[1], w))
        rel[i] = rel[i] * (1 - w) + rel[j] * w
    W["D"] = q2m(q)
    W["pel"] = rel.copy()
    W["pel"][:, :2] += root
    # resample [S, E] to N+1 frames at 30 fps
    N = max(2, int(round((E - S) / fps * FPS)))
    ts = S + np.arange(N + 1) * (E - S) / N
    out = resample(W, ts)
    out["fps"] = FPS
    rootN = p0[None] + (np.arange(N + 1) / N)[:, None] * (p1 - p0)[None]
    disp = p1 - p0
    # face the travel (or, in place, the mean heading) along -Y, root starting at the origin
    # the body faces -Y like every other clip; a straight forward (or backward) travel is put
    # exactly on that axis
    rot = -float(np.mean(heading(out["D"])))
    if np.linalg.norm(disp) > 0.05 * (E - S) / fps:
        ang = math.atan2(disp[1], disp[0])
        fwd_rot = -math.pi / 2 - ang       # travel -> -Y
        back_rot = math.pi / 2 - ang       # travel -> +Y (walking backwards)
        for cand in (fwd_rot, back_rot):
            if abs((cand - rot + math.pi) % (2 * math.pi) - math.pi) < math.radians(35):
                rot = cand
                break
    out = rotate_about_z(out, rot, (0.0, 0.0))
    Rz = rotz(np.array(rot))
    rootN = np.concatenate([rootN, np.zeros((N + 1, 1))], 1) @ Rz.T
    off = rootN[0].copy()
    out["pel"] = out["pel"] - off
    rootN = rootN - off
    out["root"] = rootN
    out["loop"] = True
    out["src_window"] = [s / fps, e / fps]
    out["loop_match"] = err
    out["seconds"] = (E - S) / fps
    return out


def add_breathing(C, cycles, amp_deg, breaths=1):
    """For a near-still loop (lying, sleeping, standing): repeat it `cycles` times and lay `breaths`
    breaths over the whole - the chest lifts (spine_02/03 extend, the clavicles rise, the head
    counter-rotates) - so the loop stays seamless. STORY_BIBLE 2.1: a downed man is never still."""
    N = C["D"].shape[0] - 1
    idx = np.r_[np.tile(np.arange(N), cycles), 0]
    out = dict(C)
    out["D"] = C["D"][idx].copy()
    out["pel"] = C["pel"][idx].copy()
    out["root"] = np.repeat(C["root"][:1], len(idx), axis=0)
    M = len(idx) - 1
    ph = np.arange(M + 1) / M * 2 * math.pi * breaths
    # an inhale is quicker than the exhale: a skewed wave
    w = 0.5 - 0.5 * np.cos(ph + 0.35 * np.sin(ph))
    lat = np.einsum("tij,j->ti", out["D"][:, BI["spine_03"]], np.array([1.0, 0, 0]))
    for b, f in (("spine_02", -0.4), ("spine_03", -1.0), ("neck_01", 0.6), ("head", 0.4),
                 ("clavicle_l", -0.5), ("clavicle_r", -0.5)):
        R = axis_angle(lat, np.radians(amp_deg) * f * w)
        out["D"][:, BI[b]] = R @ out["D"][:, BI[b]]
    # the children of the rotated bones ride along: re-apply each rotation to their subtree
    for b, f in (("spine_02", -0.4), ("spine_03", -1.0), ("neck_01", 0.6), ("clavicle_l", -0.5), ("clavicle_r", -0.5)):
        R = axis_angle(lat, np.radians(amp_deg) * f * w)
        for c in range(NB):
            p, inside = PAR[c], False
            while p >= 0:
                if p == BI[b]:
                    inside = True
                    break
                p = PAR[p]
            if inside:
                out["D"][:, c] = R @ out["D"][:, c]
    out["seconds"] = C["seconds"] * cycles
    return out


# =============================================================================================
# crit round 1: authored layers on top of the capture (all per frame, seam-safe on loops)
# =============================================================================================
def to_local(D):
    """World deltas -> parent-relative deltas (L_b = D_parent^T D_b; rest-aligned axes)."""
    L = D.copy()
    for b in range(NB):
        p = PAR[b]
        if p >= 0:
            L[:, b] = np.einsum("tji,tjk->tik", D[:, p], D[:, b])
    return L


def from_local(L):
    D = L.copy()
    for b in range(NB):           # bone_order lists parents first
        p = PAR[b]
        if p >= 0:
            D[:, b] = D[:, p] @ L[:, b]
    return D


def lslerp(A, B, t):
    """Per-frame slerp of rotation arrays (...,3,3) with weights t broadcast over the leading axes."""
    qa, qb = m2q(A), m2q(B)
    t = np.broadcast_to(np.asarray(t, float), qa.shape[:-1])
    return q2m(qslerp(qa, qb, t))


def envelope(times, pts):
    """Piecewise-linear weight from [[t, w], ...] (seconds), smoothstepped between keys."""
    pts = sorted(pts)
    out = np.zeros(len(times))
    for i, t in enumerate(times):
        if t <= pts[0][0]:
            out[i] = pts[0][1]
        elif t >= pts[-1][0]:
            out[i] = pts[-1][1]
        else:
            for (t0, w0), (t1, w1) in zip(pts[:-1], pts[1:]):
                if t0 <= t <= t1:
                    out[i] = w0 + (w1 - w0) * smoothstep((t - t0) / max(t1 - t0, 1e-6))
                    break
    return out


HAND_SHAPES = {
    # degrees per joint (01, 02, 03), as in finger_curl. "adduct": share of the rest pose's finger
    # splay taken out (the MPFB rest hand is spread flat); "tuck": thumb rolled in toward the palm.
    # crit round 2: a living hand is never flat - relaxed is 20-45 deg, more toward the little finger.
    "relaxed": None, "grip": None,
    "relaxed2": {"thumb": (14, 16, 12), "index": (20, 26, 14), "middle": (25, 32, 16), "ring": (31, 38, 18),
                 "pinky": (38, 45, 22), "adduct": 0.65, "tuck": 14},
    "grip2": {"thumb": (28, 30, 30), "index": (62, 82, 45), "middle": (66, 86, 45), "ring": (70, 88, 45),
              "pinky": (72, 88, 45), "adduct": 0.85, "tuck": 30},
    "horn": {"thumb": (24, 26, 22), "index": (44, 58, 34), "middle": (50, 64, 36), "ring": (55, 70, 36),
             "pinky": (60, 72, 36), "adduct": 0.8, "tuck": 24},
    "net": {"thumb": (22, 22, 18), "index": (38, 46, 26), "middle": (42, 52, 28), "ring": (46, 56, 30),
            "pinky": (50, 60, 32), "adduct": 0.7, "tuck": 22},
    "point": {"thumb": (28, 35, 25), "index": (2, 4, 2), "middle": (70, 90, 45), "ring": (72, 92, 45),
              "pinky": (74, 92, 45), "adduct": 0.8, "tuck": 28},
    "cup": {"thumb": (14, 14, 10), "index": (22, 32, 18), "middle": (25, 35, 20), "ring": (28, 38, 20),
            "pinky": (30, 40, 22), "adduct": 0.9, "tuck": 10},
    "fist": {"thumb": (30, 35, 35), "index": (80, 95, 50), "middle": (82, 95, 50), "ring": (84, 95, 50),
             "pinky": (85, 95, 50), "adduct": 0.9, "tuck": 34},
}
HAND_SHAPES["relaxed"] = HAND_SHAPES["relaxed2"]
for _k in ("grip", "pole", "rope", "stick"):
    HAND_SHAPES[_k] = HAND_SHAPES["grip2"]


def finger_shape(shape):
    return finger_curl_custom(HAND_SHAPES[shape])


def finger_curl_custom(curls):
    """Per finger bone, the rest-space rotation (world delta relative to the hand): each joint bent
    toward the palm about its own knuckle axis, the fingers drawn together (adduct) and the thumb
    rolled in (tuck)."""
    out = {}
    for s in ("l", "r"):
        hand = H("hand_" + s)
        side = 1 if s == "l" else -1
        across = H("index_01_" + s) - H("pinky_01_" + s)
        along = nrm(H("middle_01_" + s) - hand)
        pn = nrm(np.cross(along, across))
        if (pn @ np.array([-side, 0, -0.6])) < 0:
            pn = -pn
        dmid = T("middle_01_" + s) - H("middle_01_" + s)
        dmid = nrm(dmid - (dmid @ pn) * pn)
        for f in ("thumb", "index", "middle", "ring", "pinky"):
            Dprev = np.eye(3)
            d0 = T(f"{f}_01_{s}") - H(f"{f}_01_{s}")
            if f in ("index", "ring", "pinky") and curls.get("adduct"):
                dp = nrm(d0 - (d0 @ pn) * pn)
                ang = math.atan2(np.cross(dp, dmid) @ pn, dp @ dmid)
                Dprev = axis_angle(pn, ang * curls["adduct"])
            if f == "thumb" and curls.get("tuck"):
                best = None
                for sg in (1, -1):
                    R = axis_angle(along, sg * math.radians(curls["tuck"]))
                    sc = (R @ (T(f"thumb_03_{s}") - H(f"thumb_01_{s}"))) @ pn
                    if best is None or sc > best[0]:
                        best = (sc, R)
                Dprev = best[1]
            for k in range(3):
                n = f"{f}_0{k + 1}_{s}"
                d = Dprev @ (T(n) - H(n))
                ax = nrm(np.cross(d, along)) if f == "thumb" else nrm(np.cross(d, pn))
                Dk = axis_angle(ax, math.radians(curls[f][k])) @ Dprev
                out[n] = Dk
                Dprev = Dk
    return out


FINGERS = {s: [n for n in BN if n.endswith("_" + s) and n.split("_")[0] in ("thumb", "index", "middle", "ring", "pinky")]
           for s in ("l", "r")}


def apply_hand(C, side, shape, w):
    """Blend side's fingers toward a hand shape with per-frame weight w (F,)."""
    D = C["D"]
    tgt = finger_shape(shape)
    Dh = D[:, BI["hand_" + side]]
    for n in FINGERS[side]:
        cur = np.einsum("tji,tjk->tik", Dh, D[:, BI[n]])
        D[:, BI[n]] = Dh @ lslerp(cur, np.broadcast_to(tgt[n], cur.shape), w)
    return C


def clamp_toes(C, up_max_deg=35.0, ground=None):
    """The toe (ball) bone may only bend upward (0..up_max) and only while the forefoot is near the
    floor; in the swing it is held neutral. Removes the 'ballet point' toe that scrapes at toe-off."""
    D, pel = C["D"], C["pel"]
    F = D.shape[0]
    P = fk(D, pel, np.zeros((F, 3)), np.zeros(F))
    g = ground_level(D, P) if ground is None else ground
    rep = {}
    for s in ("l", "r"):
        fb, bb = BI["foot_" + s], BI["ball_" + s]
        L = np.einsum("tji,tjk->tik", D[:, fb], D[:, bb])
        q = qcont(m2q(L))
        th = 2 * np.arctan2(q[:, 1], q[:, 0])                     # twist about the toe hinge (+X)
        th = (th + math.pi) % (2 * math.pi) - math.pi
        up = -th                                                   # +X rotation tips the toe down
        ballz = P[:, bb, 2] - g
        w = 1.0 - smoothstep((ballz - 0.035) / 0.05)
        new = np.clip(up, 0.0, math.radians(up_max_deg)) * w
        # never let the toe (boot toe: 3.5 cm past the bare toe tip) dip under the floor: where the
        # pitched foot would push it in (toe-off, early swing), bend the toe up just enough
        tip = np.array(FC[s]["toe"]) - H("ball_" + s)
        tip = tip * (1 + 0.035 / np.linalg.norm(tip))
        X = np.array([1.0, 0, 0])
        need = np.full(F, math.radians(60.0))
        done = np.zeros(F, bool)
        for k_ang in np.radians(np.arange(0, 61, 1.0)):
            z = P[:, bb, 2] + np.einsum("tij,j->ti", D[:, fb] @ axis_angle(X, -k_ang), tip)[:, 2] - g
            ok = (z >= 0.002) & ~done
            need[ok] = k_ang
            done |= ok
        new = gauss_smooth(np.maximum(new, need), 1.0)
        D[:, bb] = D[:, fb] @ axis_angle(X, -new)
        rep[s] = {"down_removed_max_deg": round(float(np.degrees(np.clip(-up, 0, None)).max()), 1),
                  "up_max_deg": round(float(np.degrees(new).max()), 1),
                  "kept_off_floor_frames": int((need > 0).sum())}
    C["toe_clamp"] = rep
    return C


def amplify_arm_swing(C, k):
    """Additive arm-swing layer: scale the upper/lower arm's motion about its clip mean."""
    L = to_local(C["D"])
    for s in ("l", "r"):
        ks = k.get(s, 1.0) if isinstance(k, dict) else k      # finisher: per side ({"l": .., "r": ..})
        for b, kk in ((f"upperarm_{s}", ks), (f"lowerarm_{s}", 1 + (ks - 1) * 0.6)):
            q = qcont(m2q(L[:, BI[b]]))
            qm = nrm(q.mean(0))
            L[:, BI[b]] = q2m(qslerp(np.broadcast_to(qm, q.shape), q, np.full(len(q), kk)))
    C["D"] = from_local(L)
    return C


def make_upright(C, f, raise_m, head_f=0.5):
    """Straighten a crouched stance by f: the pelvis loses that share of its pitch/roll, the spine
    and neck that share of their bend; the pelvis is raised and the foot lock re-solves the legs."""
    D = C["D"]
    F = D.shape[0]
    P0 = fk(D, C["pel"], C["root"], np.zeros(F))
    ank = {s: P0[:, BI["foot_" + s]].copy() for s in ("l", "r")}
    yaw = heading(D)
    L = to_local(D)
    L[:, BI["pelvis"]] = lslerp(D[:, BI["pelvis"]], rotz(yaw), f)
    I = np.broadcast_to(np.eye(3), L[:, 0].shape)
    for b, ff in (("spine_01", f), ("spine_02", f), ("spine_03", f), ("neck_01", f * head_f)):
        L[:, BI[b]] = lslerp(L[:, BI[b]], I, ff)
    C["D"] = from_local(L)
    C["pel"] = C["pel"].copy()
    C["pel"][:, 2] += raise_m
    # crit round 3: the feet stay where they stood (the pelvis turn must not swing the legs: a run's
    # contacts are found on these feet)
    C["D"] = solve_legs(C["D"], C["pel"], C["root"], ank)
    return C


def make_crouch(C, drop_m, lean_deg):
    """Soften a stance: lower the pelvis (the foot lock re-solves the knees) and lean the trunk
    forward (pelvis 40%, spine_02/03 30% each), the neck taking back half so the gaze holds."""
    F = C["D"].shape[0]
    P0 = fk(C["D"], C["pel"], np.zeros((F, 3)), np.zeros(F))
    ank = {s: P0[:, BI["foot_" + s]].copy() for s in ("l", "r")}
    L = to_local(C["D"])
    lat = np.einsum("tij,j->ti", C["D"][:, BI["pelvis"]], np.array([1.0, 0, 0]))
    lat[:, 2] = 0
    a = math.radians(lean_deg)
    L[:, BI["pelvis"]] = axis_angle(lat, np.full(len(lat), 0.4 * a)) @ L[:, BI["pelvis"]]
    X = np.array([1.0, 0, 0])
    for b, f in (("spine_02", 0.3), ("spine_03", 0.3), ("neck_01", -0.5)):
        L[:, BI[b]] = axis_angle(X, f * a) @ L[:, BI[b]]
    C["D"] = from_local(L)
    C["pel"] = C["pel"].copy()
    C["pel"][:, 2] -= drop_m
    # the feet stay where they stood: the knees take the drop
    C["D"] = solve_legs(C["D"], C["pel"], np.zeros((F, 3)), ank)
    return C


GRAFT_BONES = ["spine_03", "neck_01", "head", "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
               "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r"]


def graft_pose(C, src_M, at_s, env, bones=None):
    """Blend the listed bones' parent-relative rotations toward one pose of another take (a flinch,
    a guard) with a time envelope [[t, w], ...]."""
    i = int(round(at_s * src_M["fps"]))
    Ls = to_local(src_M["D"][i:i + 1])[0]
    L = to_local(C["D"])
    F = L.shape[0]
    w = envelope(np.arange(F) / FPS, env)
    for b in bones or GRAFT_BONES:
        L[:, BI[b]] = lslerp(L[:, BI[b]], np.broadcast_to(Ls[BI[b]], L[:, BI[b]].shape), w)
    C["D"] = from_local(L)
    return C


def retime_loop(C, factor):
    """Play a loop `factor` times faster (fewer frames, same cycle, root line kept): small speed
    trims only (|factor-1| <= 0.12)."""
    N = C["D"].shape[0] - 1
    N2 = max(2, int(round(N / factor)))
    ts = np.arange(N2 + 1) * N / N2
    out = resample(C, ts)
    out["fps"] = FPS
    r = C["root"]
    out["root"] = r[0][None] + (ts / N)[:, None] * (r[-1] - r[0])[None]
    for k in ("loop", "src_window", "loop_match"):
        out[k] = C.get(k)
    out["seconds"] = C["seconds"] * N2 / N
    out["retime"] = round(N / N2, 4)
    return out


MIRROR = np.array([BI[n[:-2] + ("_r" if n.endswith("_l") else "_l")] if n[-2:] in ("_l", "_r") else BI[n] for n in BN])
SX = np.diag([-1.0, 1.0, 1.0])


def mirror_clip(C):
    """Left/right mirror (the X axis is the figure's left): D'_b = S D_m(b) S."""
    out = dict(C)
    out["D"] = np.einsum("ij,tbjk,kl->tbil", SX, C["D"][:, MIRROR], SX)
    out["pel"] = C["pel"] * np.array([-1.0, 1, 1])
    out["root"] = C["root"] * np.array([-1.0, 1, 1])
    if "root_yaw" in C:
        out["root_yaw"] = -C["root_yaw"]
    out["contacts"] = {"l": C["contacts"]["r"], "r": C["contacts"]["l"]}
    return out


def feet_mid(P, i):
    a = (P[i, BI["foot_l"]] + P[i, BI["foot_r"]] + P[i, BI["ball_l"]] + P[i, BI["ball_r"]]) / 4
    return np.array([a[0], a[1], 0.0])


def rel_D(C, i):
    ry = C.get("root_yaw", np.zeros(C["D"].shape[0]))[i]
    R = rotz(np.array(-ry))
    return np.einsum("ij,bjk->bik", R, C["D"][i]), R @ (C["pel"][i] - C["root"][i] * np.array([1, 1, 0]))


def bake_root(C, start="feet", end="feet"):
    """One-shot root motion: the Root bone carries the travel and the turn. Start / end anchors are
    'feet' (mid of the feet, facing = body heading) or 'pelvis', or an explicit (xy, yaw) given in
    C['start_root'] / C['end_root']. The root moves along by the body's own progress (pelvis path
    plus turning) between them. The motion is then moved so the root starts at the origin, yaw 0."""
    D, pel = C["D"], C["pel"]
    F = D.shape[0]
    P = fk(D, pel, np.zeros((F, 3)), np.zeros(F))
    yaw = gauss_smooth(heading(D), 2.0)

    def anchor(i, mode):
        if mode == "feet":
            return feet_mid(P, i), float(yaw[i])
        return np.array([pel[i, 0], pel[i, 1], 0.0]), float(yaw[i])
    a0, y0 = C.get("start_root") or anchor(0, start)
    a1, y1 = C.get("end_root") or anchor(F - 1, end)
    a0, a1 = np.asarray(a0, float), np.asarray(a1, float)
    # keep the end yaw on the same unwrap branch as the body heading
    y1 = y1 + 2 * math.pi * round((float(yaw[-1]) - y1) / (2 * math.pi)) if "end_root" not in C else y1
    v = np.zeros(F)
    v[1:] = np.linalg.norm(np.diff(gauss_smooth(pel[:, :2], 2.0), axis=0), axis=1) + \
        0.25 * np.abs(np.diff(yaw))
    cum = np.cumsum(v)
    w = cum / cum[-1] if cum[-1] > 0.02 else np.arange(F) / max(F - 1, 1)
    root = a0[None] + w[:, None] * (a1 - a0)[None]
    ryaw = y0 + w * (y1 - y0)
    # normalise: root starts at the origin facing -Y
    Rz = rotz(np.array(-y0))
    C["D"] = np.einsum("ij,tbjk->tbik", Rz, D)
    C["pel"] = (pel - a0) @ Rz.T
    C["root"] = (root - a0) @ Rz.T
    C["root"][:, 2] = 0.0
    C["root_yaw"] = ryaw - y0
    return C


def settle_into(C, T, seconds=1.0, step_s=0.42):
    """Append a settle that ends exactly on frame 0 of clip T (pose relative to its root): the body
    blends over, each foot that is more than 2.5 cm off its spot in T takes one small step (the
    farther foot first), the other stays planted. Sets C['end_root'] so bake_root ends where T starts."""
    D, pel = C["D"], C["pel"]
    F = D.shape[0]
    P = fk(D, pel, np.zeros((F, 3)), np.zeros(F))
    a1 = feet_mid(P, F - 1)
    y1 = float(gauss_smooth(heading(D), 2.0)[-1])
    TD, Tp = rel_D(T, 0)
    R = rotz(np.array(y1))
    Dt = np.einsum("ij,bjk->bik", R, TD)
    pt = R @ Tp + a1
    S = max(2, int(round(seconds * FPS)))
    u = smoothstep(np.arange(1, S + 1) / S)
    Ll = to_local(D[-1:])[0]
    Lt = to_local(Dt[None])[0]
    Ln = lslerp(np.broadcast_to(Ll, (S,) + Ll.shape), np.broadcast_to(Lt, (S,) + Lt.shape), u[:, None])
    Dn = from_local(Ln)
    pn = pel[-1][None] * (1 - u)[:, None] + pt[None] * u[:, None]
    Pt = fk(Dt[None], pt[None], np.zeros((1, 3)), np.zeros(1))[0]
    ank = {}
    dist = {s: float(np.linalg.norm((Pt[BI["foot_" + s]] - P[-1, BI["foot_" + s]])[:2])) for s in ("l", "r")}
    order = sorted(dist, key=lambda s: -dist[s])
    for k, s in enumerate(order):
        p0, p1 = P[-1, BI["foot_" + s]], Pt[BI["foot_" + s]]
        tt = np.arange(1, S + 1) / FPS
        if dist[s] < 0.025:
            x = u
            lift = np.zeros(S)
        else:
            t0 = 0.12 + k * 0.38 * seconds
            loc = np.clip((tt - t0) / step_s, 0, 1)
            x = smoothstep(loc)
            lift = 0.055 * np.sin(math.pi * loc) * min(1.0, dist[s] / 0.1)
        ank[s] = p0[None] + x[:, None] * (p1 - p0)[None]
        ank[s][:, 2] += lift
    Dn = solve_legs(Dn, pn, np.zeros((S, 3)), ank)
    C["D"] = np.concatenate([D, Dn])
    C["pel"] = np.concatenate([pel, pn])
    C["root"] = np.zeros((F + S, 3))
    C["end_root"] = (a1, y1)
    C["seconds"] = C["seconds"] + S / FPS
    C["settle"] = {"into": T.get("name"), "seconds": S / FPS, "feet_moved_cm": {s: round(dist[s] * 100, 1) for s in dist}}
    return C


def blend_from(C, T, seconds):
    """Start clip C from frame 0 of clip T (relative to its root, placed at C's origin): the first
    `seconds` blend from T's pose into C's own motion."""
    TD, Tp = rel_D(T, 0)
    K = max(2, int(round(seconds * FPS)))
    K = min(K, C["D"].shape[0] - 1)
    u = smoothstep(np.arange(K) / K)
    L = to_local(C["D"][:K])
    Lt = to_local(TD[None])[0]
    L = lslerp(np.broadcast_to(Lt, L.shape), L, u[:, None])
    C["D"][:K] = from_local(L)
    C["pel"][:K] = Tp[None] * (1 - u)[:, None] + C["pel"][:K] * u[:, None]
    C["start_root"] = (np.zeros(3), 0.0)
    return C


def hold_pose(C, i, seconds):
    """A loop of `seconds` holding frame i of C (relative to C's root at i), root at the origin."""
    D, p = rel_D(C, i)
    N = int(round(seconds * FPS))
    out = {"D": np.repeat(D[None], N + 1, 0), "pel": np.repeat(p[None], N + 1, 0), "fps": FPS,
           "root": np.zeros((N + 1, 3)), "loop": True, "src_window": C["src_window"], "seconds": N / FPS,
           "loop_match": 0.0}
    return out


def add_twitches(C, events):
    """Small involuntary movements on a still loop: [[t, dur, bone, [axis], deg], ...] (rest axes)."""
    L = to_local(C["D"])
    F = L.shape[0]
    ts = np.arange(F) / FPS
    for t, dur, b, ax, deg in events:
        loc = np.clip((ts - t) / dur, 0, 1)
        w = np.sin(math.pi * loc) ** 2
        L[:, BI[b]] = L[:, BI[b]] @ axis_angle(np.array(ax, float), np.radians(deg) * w)
    C["D"] = from_local(L)
    return C


def time_map_hold(a, b, th, extra, fps):
    """Source frame times for a trim [a,b] whose moment th is held `extra` seconds longer (the
    0.3 s around it played slowed down)."""
    w = 0.15
    seg = [(a, th - w, 1.0), (th - w, th + w, (2 * w) / (2 * w + extra)), (th + w, b, 1.0)]
    ts = []
    t = a
    for s0, s1, rate in seg:
        while t < s1 - 1e-9:
            ts.append(t)
            t += rate / FPS
    ts.append(b)
    return np.array(ts) * fps


def time_map_warp(a, b, warp, fps, reverse=False):
    """Source frame times for a trim [a,b] played at piecewise rates: warp = [[t0, t1, rate], ...]
    (rate > 1 plays that stretch faster); reverse plays the trim backwards (the rates still apply)."""
    def rate_at(t):
        for t0, t1, r in warp or []:
            if t0 <= t < t1:
                return r
        return 1.0
    ts = []
    if not reverse:
        t = a
        while t < b - 1e-9:
            ts.append(t)
            t += rate_at(t) / FPS
        ts.append(b)
    else:
        t = b
        while t > a + 1e-9:
            ts.append(t)
            t -= rate_at(t - 1e-6) / FPS
        ts.append(a)
    return np.array(ts) * fps


def make_oneshot(M, a, b, anchor="feet", hold=None, warp=None, reverse=False):
    fps = M["fps"]
    s, e = int(round(a * fps)), int(round(b * fps))
    e = min(e, M["D"].shape[0] - 1)
    N = max(1, int(round((e - s) / fps * FPS)))
    if hold:
        tsrc = time_map_hold(a, min(b, e / fps), hold[0], hold[1], fps)
        N = len(tsrc) - 1
        out = resample(M, tsrc)
    elif warp or reverse:
        tsrc = time_map_warp(a, min(b, e / fps), warp, fps, reverse)
        N = len(tsrc) - 1
        out = resample(M, tsrc)
    else:
        out = resample(M, s + np.arange(N + 1) * (e - s) / N)
    out["fps"] = FPS
    yaw0 = heading(out["D"][:3]).mean()
    out = rotate_about_z(out, -yaw0, (0.0, 0.0))
    P = fk(out["D"], out["pel"], np.zeros((N + 1, 3)), np.zeros(N + 1))
    if anchor == "feet":
        c = (P[0, BI["foot_l"]] + P[0, BI["foot_r"]]) / 2
    else:
        c = out["pel"][0]
    out["pel"] = out["pel"] - np.array([c[0], c[1], 0.0])
    out["root"] = np.zeros((N + 1, 3))
    out["loop"] = False
    out["src_window"] = [s / fps, e / fps]
    out["seconds"] = N / FPS
    return out


# =============================================================================================
# contacts, foot lock, leg IK
# =============================================================================================
def ground_level(D, P):
    lows = []
    for s in ("l", "r"):
        h, b_, t = contact_points(D, P, s)
        lows.append(np.minimum.reduce([h[:, 2], b_[:, 2], t[:, 2]]))
    low = np.minimum(lows[0], lows[1])
    return float(np.percentile(low, 5))


def clean_mask(m, min_on=3, max_gap=2):
    m = m.copy()
    n = len(m)
    # fill short gaps
    i = 0
    while i < n:
        if not m[i]:
            j = i
            while j < n and not m[j]:
                j += 1
            if 0 < i and j < n and j - i <= max_gap:
                m[i:j] = True
            i = j
        else:
            i += 1
    # drop short spans
    i = 0
    while i < n:
        if m[i]:
            j = i
            while j < n and m[j]:
                j += 1
            if j - i < min_on:
                m[i:j] = False
            i = j
        else:
            i += 1
    return m


def spans(m):
    out, i, n = [], 0, len(m)
    while i < n:
        if m[i]:
            j = i
            while j < n and m[j]:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


H_ON, V_ON = 0.035, 0.45


def detect_contacts(D, P, fps, h_on=None, v_on=None):
    H_ON_, V_ON_ = (h_on or H_ON), (v_on or V_ON)
    out = {}
    for s in ("l", "r"):
        pts = contact_points(D, P, s)
        vs = []
        for p in pts:
            v = np.zeros(len(p))
            v[1:] = np.linalg.norm(np.diff(p[:, :2], axis=0), axis=1) * fps
            v[0] = v[1] if len(v) > 1 else 0
            vs.append(gauss_smooth(v, 0.7))
        heel, ball, toe = [p.copy() for p in pts]
        # each foot's own floor: a capture whose skeleton fit makes one foot hover (CMU marker
        # offsets, uneven bone lengths) still has its stance found; the lock then grounds it
        fl = np.percentile(np.minimum.reduce([heel[:, 2], ball[:, 2], toe[:, 2]]), 5) - GROUND0
        fl = min(max(fl, 0.0), 0.12)
        for p in (heel, ball, toe):
            p[:, 2] -= fl
        # lying or sitting (pelvis low): a resting foot is a contact a little higher up, so the
        # heels lie on the floor instead of hovering
        low_body = P[:, BI["pelvis"], 2] - GROUND0 < 0.5
        hon = np.where(low_body, 0.12, H_ON_)
        ball_c = (ball[:, 2] < hon) & (vs[1] < V_ON_)
        toe_c = (toe[:, 2] < hon) & (vs[2] < V_ON_)
        # heel strike: a toe-up heel coming down is caught a little higher and faster (the target's
        # heel sits closer under the ankle than a real calcaneus, so it would otherwise hover)
        heel_c = ((heel[:, 2] < max(0.05, H_ON_)) & (vs[0] < max(0.6, V_ON_)) & (heel[:, 2] <= ball[:, 2] + 0.01)) | \
            (low_body & (heel[:, 2] < 0.12) & (vs[0] < V_ON_))
        any_c = clean_mask(heel_c | ball_c | toe_c)
        out[s] = {"heel": heel_c & any_c, "ball": ball_c & any_c, "toe": toe_c & any_c, "any": any_c, "floor": fl}
    return out


BODY_R = {"pelvis": 0.09, "spine_01": 0.09, "spine_02": 0.09, "spine_03": 0.10, "neck_01": 0.06, "head": 0.09,
          "clavicle_l": 0.05, "clavicle_r": 0.05, "upperarm_l": 0.06, "upperarm_r": 0.06, "lowerarm_l": 0.045,
          "lowerarm_r": 0.045, "hand_l": 0.025, "hand_r": 0.025, "calf_l": 0.05, "calf_r": 0.05}
BODY_IDX = np.array([BI[n] for n in BODY_R])
BODY_RAD = np.array(list(BODY_R.values()))


def body_penetration(P):
    """Per frame, how far the deepest body point (joint less its flesh radius) is below the floor."""
    z = P[:, BODY_IDX, 2] - BODY_RAD[None] - GROUND0
    # the head joint sits at the skull base; the back of the skull reaches ~9 cm behind it
    return np.clip(-z.min(1), 0, None)


def two_bone_ik(hip, knee, ankle, target, l1, l2, soft=0.993, hint=None):
    """New knee and reached ankle for hip->target, knee kept in the original bend plane;
    soft extension near full reach (no knee pop)."""
    x = target - hip
    d = np.linalg.norm(x, axis=1)
    L = l1 + l2
    ds = soft * L
    dd = d.copy()
    over = d > ds
    dd[over] = ds + (L - ds) * (1 - np.exp(-(d[over] - ds) / (L - ds)))
    dd = np.clip(dd, abs(l1 - l2) + 1e-4, L - 1e-5)
    xh = nrm(x)
    a = (l1 * l1 - l2 * l2 + dd * dd) / (2 * dd)
    h = np.sqrt(np.clip(l1 * l1 - a * a, 0, None))
    # the knee keeps its hinge axis (the normal of the original hip-knee-ankle plane); on a nearly
    # straight leg that normal is noise, so the thigh's own hinge axis (hint) takes over smoothly:
    # no knee flips or sideways knee swings when a lock moves a straight leg's ankle
    n = np.cross(knee - hip, ankle - knee)
    if hint is not None:
        n = n + 0.05 * l1 * l2 * nrm(hint)
    n = n - (n * xh).sum(1, keepdims=True) * xh
    yv = nrm(np.cross(xh, nrm(n)))
    new_knee = hip + a[:, None] * xh + h[:, None] * yv
    reached = hip + dd[:, None] * xh
    return new_knee, reached


def solve_legs(D, pel, root, ankle_tgt, legs=("l", "r")):
    """Re-aim thigh and calf so each ankle reaches ankle_tgt[s] (F,3). Foot world rotations kept."""
    F = D.shape[0]
    P = fk(D, pel, root, np.zeros(F))
    D = D.copy()
    for s in legs:
        tb, cb, fb = BI["thigh_" + s], BI["calf_" + s], BI["foot_" + s]
        hip, knee, ank = P[:, tb], P[:, cb], P[:, fb]
        hint = np.einsum("tij,j->ti", D[:, tb], np.array([1.0, 0.0, 0.0]))     # the knee's hinge axis at rest
        nk, reached = two_bone_ik(hip, knee, ank, ankle_tgt[s], L_THIGH[s], L_CALF[s], hint=hint)
        R1 = rot_between(knee - hip, nk - hip)
        D[:, tb] = R1 @ D[:, tb]
        ca_dir = np.einsum("tij,tj->ti", R1, ank - knee)
        R2 = rot_between(ca_dir, reached - nk)
        D[:, cb] = R2 @ R1 @ D[:, cb]
    return D


def foot_lock(M, tri=False):
    """M: D, pel, root (F,..). Returns cleaned D, pel and the contact report."""
    D, pel, root = M["D"].copy(), M["pel"].copy(), M["root"].copy()
    F = D.shape[0]
    fps = M["fps"]
    P = fk(D, pel, root, np.zeros(F))
    g = ground_level(D, P)
    pel[:, 2] -= g - GROUND0
    P = fk(D, pel, root, np.zeros(F))
    C = detect_contacts(D, P, fps, M.get("contact_h"), M.get("contact_v"))
    blend = max(2, int(0.12 * fps))
    ank_tgt = {}
    for s in ("l", "r"):
        heel, ball, toe = contact_points(D, P, s)
        pts = {"heel": heel, "ball": ball, "toe": toe}
        c = C[s]
        delta = np.zeros((F, 3))
        inside = np.zeros(F, bool)
        for (i0, i1) in spans(c["any"]):
            anchor, piv, low_min, dz_hold = None, None, None, 0.0
            for t in range(i0, i1):
                if c["ball"][t] and c["toe"][t] and piv in ("ball", "toe") and \
                        pts["ball"][t][2] > pts["toe"][t][2] + 0.012:
                    p = "toe"                 # rolled up onto the toes: the toe tip is the pivot
                elif c["ball"][t]:
                    p = "ball"
                elif c["heel"][t]:
                    p = "heel"
                elif c["toe"][t]:
                    p = "toe"
                else:
                    p = piv or "ball"
                switched = p != piv
                if p != piv:
                    if piv is None:
                        anchor = pts[p][t].copy()
                        anchor[2] = GROUND0
                    else:
                        # hand over without a jump: keep the old pivot where it is pinned this
                        # frame and take the new pivot wherever that puts it (height included)
                        anchor = pts[p][t] + (anchor - pts[piv][t])
                        anchor[2] = GROUND0
                    piv = p
                d = anchor - pts[p][t]
                # a foot that really repositions while loaded (drawn in under the body when getting
                # up, a shuffle) must not pile up a correction that snaps out later: beyond a few cm the
                # pin follows the foot (a slow, honest slide instead of a knee pop at release)
                dh = float(np.linalg.norm(d[:2]))
                cap = 0.08 - 0.055 * smoothstep(((t - i0) / fps - 0.8) / 0.6)    # steps: firm; long holds: 2.5 cm
                if M.get("pin_cap"):          # pivot turns: the ball stays pinned while the foot swivels
                    cap = M["pin_cap"]
                if dh > cap:
                    anchor[:2] -= d[:2] * (1 - cap / dh)
                    d = anchor - pts[p][t]
                # pinned (pivot held, height on the floor) until the whole foot starts to rise off its
                # lowest point of this contact (toe-off); then the pin lets go smoothly: the
                # horizontal hold fades and the height keeps its last offset, so a rising foot is not
                # pushed back into the floor (which bends the knee in a pop)
                low = pts[p][t][2]
                low_min = low if (low_min is None or switched) else min(low_min, low)
                wl = 1.0 - smoothstep((low - low_min - 0.025) / 0.03)
                wv = 1.0 - smoothstep((low - low_min - 0.006) / 0.03)
                if wv >= 1.0:
                    dz_hold = d[2]
                d[:2] *= wl
                d[2] = wv * d[2] + (1 - wv) * dz_hold
                delta[t] = d
                inside[t] = True
        # ease in the vertical correction over the first frames of a contact, the horizontal is
        # exact; after a contact, blend the whole correction back to zero during the swing
        w = np.zeros(F)
        for (i0, i1) in spans(inside):
            for t in range(i0, i1):
                w[t] = 1.0
            # fade out after
            last = delta[i1 - 1].copy()
            nxt = next((a for (a, _b) in spans(inside) if a >= i1), F)
            L = max(1, min(int(0.25 * fps), (nxt - i1) // 2 + 1))
            for k in range(1, L + 1):
                t = i1 - 1 + k
                if t >= F or inside[t]:
                    break
                delta[t] = last * (1 - smoothstep(k / L))
            # vertical ease-in at the start
            for k in range(min(blend, i1 - i0)):
                delta[i0 + k, 2] *= smoothstep((k + 1) / (blend + 1))
            # fade in before (pre-contact): match the first correction gradually during the descent
            first = delta[i0].copy()
            first[2] = 0
            prv = max([b_ for (_a, b_) in spans(inside) if b_ <= i0], default=-1)
            Lb = max(1, min(int(0.2 * fps), (i0 - prv) // 2))
            for k in range(1, Lb + 1):
                t = i0 - k
                if t < 0 or inside[t] or t <= prv:
                    break
                delta[t] = delta[t] + first * (1 - smoothstep(k / Lb))
        ank_tgt[s] = P[:, BI["foot_" + s]] + delta
        # floor: no contact point under the ground at any time
        hz = np.minimum.reduce([pts[k][:, 2] + delta[:, 2] for k in pts])
        lift = np.clip(GROUND0 - hz, 0, None)
        ank_tgt[s][:, 2] += lift
        if os.environ.get("RT_DEBUG"):
            print("DBG", s, "delta z", (delta[:24, 2] * 100).round(1).tolist(), "\nDBG", s, "lift", (lift[:24] * 100).round(1).tolist(),
                  "\nDBG", s, "delta x", (delta[:24, 0] * 100).round(1).tolist())
    # pelvis drop where a target is out of comfortable reach
    drop = np.zeros(F)
    for s in ("l", "r"):
        hip = P[:, BI["thigh_" + s]]
        L = (L_THIGH[s] + L_CALF[s]) * 0.993
        x = ank_tgt[s] - hip
        hd2 = (x[:, :2] ** 2).sum(1)
        need = np.sqrt(np.clip(L * L - hd2, 0, None))
        dz = hip[:, 2] - ank_tgt[s][:, 2] - need
        # only where the lock moved the ankle: an untouched leg is reachable by construction
        moved = np.linalg.norm(ank_tgt[s] - P[:, BI["foot_" + s]], axis=1) > 0.002
        # (not while lying or sitting: the body-on-floor rule owns the pelvis height there)
        upright = P[:, BI["pelvis"], 2] - GROUND0 > 0.55
        drop = np.maximum(drop, np.where(moved & upright, np.clip(dz, 0, 0.12), 0))
    if drop.max() > 0:
        # widen and smooth so the drop eases in
        k = int(0.15 * fps)
        wide = np.array([drop[max(0, i - k):i + k + 1].max() for i in range(F)])
        drop = gauss_smooth(wide, 0.08 * fps, wrap=tri is False and M.get("loop", False))
        pel[:, 2] -= drop
    # the body never sinks into the floor (lying, sitting, kneeling): lift the pelvis by the
    # deepest penetration of a body point (joint minus flesh radius), eased
    P = fk(D, pel, root, np.zeros(F))
    pen = body_penetration(P)
    lift = np.zeros(F)
    if pen.max() > 0.003:
        k = int(0.1 * fps)
        wide = np.array([pen[max(0, i - k):i + k + 1].max() for i in range(F)])
        lift = gauss_smooth(wide, 0.05 * fps)
        lift = np.maximum(lift, pen)
        pel[:, 2] += lift
    D = solve_legs(D, pel, root, ank_tgt)
    rep = {"ground_shift_m": float(g - GROUND0), "pelvis_drop_max_m": float(drop.max()),
           "body_lift_max_m": float(lift.max()),
           "contacts": C}
    return D, pel, rep


def lock_motion(M):
    """Foot lock; loops are processed on three copies and the middle one kept (consistent seam)."""
    if not M["loop"]:
        D, pel, rep = foot_lock(M)
        out = dict(M)
        out["D"], out["pel"] = D, pel
        out["contacts"] = rep["contacts"]
        out["lock"] = rep
        return out
    N = M["D"].shape[0] - 1           # frame N == frame 0
    disp = M["root"][N] - M["root"][0]
    D1, pel1, root1 = M["D"][:N], M["pel"][:N], M["root"][:N]
    D3 = np.concatenate([D1, D1, D1, D1[:1]])
    pel3 = np.concatenate([pel1 - disp, pel1, pel1 + disp, pel1[:1] + 2 * disp])
    root3 = np.concatenate([root1 - disp, root1, root1 + disp, root1[:1] + 2 * disp])
    T3 = {"D": D3, "pel": pel3, "root": root3, "fps": M["fps"], "loop": True,
          "contact_h": M.get("contact_h"), "contact_v": M.get("contact_v"), "pin_cap": M.get("pin_cap")}
    D, pel, rep = foot_lock(T3, tri=True)
    # a contact held through the seam (an idle's planted feet) can hand its pivot over and creep a
    # few mm per pass; close the loop exactly: blend the last frames toward those that lead into
    # the loop start one copy earlier
    K = max(2, min(N // 4, int(0.3 * M["fps"])))
    q = m2q(D)
    for i in range(2 * N - K, 2 * N + 1):
        w = smoothstep((i - (2 * N - K)) / K)
        q[i] = qslerp(q[i], q[i - N], np.full(q.shape[1], w))
        pel[i] = pel[i] * (1 - w) + (pel[i - N] + disp) * w
    D = q2m(q)
    out = dict(M)
    out["D"] = D[N:2 * N + 1]
    out["pel"] = pel[N:2 * N + 1]
    for s in rep["contacts"]:
        for k in rep["contacts"][s]:
            if isinstance(rep["contacts"][s][k], np.ndarray):
                rep["contacts"][s][k] = rep["contacts"][s][k][N:2 * N + 1]
    out["contacts"] = rep["contacts"]
    out["lock"] = rep
    return out


# =============================================================================================
# measurements (what the preview strip reports)
# =============================================================================================
def measure(M):
    D, pel, root = M["D"], M["pel"], M["root"]
    F = D.shape[0]
    fps = M["fps"]
    P = fk(D, pel, root, np.zeros(F))
    out = {"frames": F, "seconds": (F - 1) / fps}
    slide, pen, flo, knee = {}, {}, {}, {}
    for s in ("l", "r"):
        pts = dict(zip(("heel", "ball", "toe"), contact_points(D, P, s)))
        c = M["contacts"][s]
        sp = []
        fl = []
        for t in range(1, F):
            if c["any"][t] and c["any"][t - 1]:
                p = "ball" if c["ball"][t] and c["ball"][t - 1] else ("heel" if c["heel"][t] and c["heel"][t - 1] else
                                                                       ("toe" if c["toe"][t] and c["toe"][t - 1] else None))
                if p and pts[p][t, 2] - GROUND0 < 0.015:      # planted (not the release at toe-off)
                    sp.append(np.linalg.norm(pts[p][t, :2] - pts[p][t - 1, :2]) * fps)
                    fl.append(pts[p][t, 2] - GROUND0)
        low = np.minimum.reduce([pts[k][:, 2] for k in pts]) - GROUND0
        slide[s] = {"median_cm_s": float(np.median(sp) * 100) if sp else None,
                    "p95_cm_s": float(np.percentile(sp, 95) * 100) if sp else None,
                    "max_cm_s": float(np.max(sp) * 100) if sp else None}
        pen[s] = float(-min(0.0, low.min()) * 100)
        flo[s] = float(np.max(np.abs(fl)) * 100) if fl else None
        th = P[:, BI["calf_" + s]] - P[:, BI["thigh_" + s]]
        ca = P[:, BI["foot_" + s]] - P[:, BI["calf_" + s]]
        ang = np.degrees(np.arccos(np.clip((nrm(th) * nrm(ca)).sum(1), -1, 1)))
        acc = np.abs(np.diff(ang, 2)) * fps * fps if F > 3 else np.zeros(1)
        ext = (np.linalg.norm(P[:, BI["foot_" + s]] - P[:, BI["thigh_" + s]], axis=1)
               / (L_THIGH[s] + L_CALF[s]))
        kp = P[:, BI["calf_" + s]] - root
        kj = np.linalg.norm(np.diff(kp, 2, axis=0), axis=1).max() * 100 if F > 3 else 0.0
        knee[s] = {"min_bend_deg": float(ang.min()), "max_bend_deg": float(ang.max()), "max_jerk_cm": float(kj),
                   "max_accel_deg_s2": float(acc.max()), "max_extension": float(ext.max())}
    out["plant_slide"] = slide
    # toe tip over the WHOLE clip (swing included), and a boot proxy: 3 cm longer, 1 cm lower sole
    tp, bp = {}, {}
    for s in ("l", "r"):
        bb = BI["ball_" + s]
        tip = np.array(FC[s]["toe"]) - H("ball_" + s)
        boot = tip + nrm(tip * np.array([1, 1, 0])) * 0.03 + np.array([0, 0, -0.01])
        zt = P[:, bb, 2] + np.einsum("tij,j->ti", D[:, bb], tip)[:, 2] - GROUND0
        zb = P[:, bb, 2] + np.einsum("tij,j->ti", D[:, bb], boot)[:, 2] - GROUND0 + 0.01
        tp[s] = round(float(-min(0.0, zt.min()) * 100), 2)
        bp[s] = round(float(-min(0.0, zb.min()) * 100), 2)
    out["toe_pen_cm"] = tp
    out["boot_toe_pen_cm"] = bp
    if M["loop"]:
        n_pl = sum(len([1 for (i0, _i1) in spans(M["contacts"][s]["any"][:-1])
                        if i0 > 0 or not M["contacts"][s]["any"][-2]]) for s in ("l", "r"))
        moving = np.linalg.norm(root[-1, :2] - root[0, :2]) > 0.05
        out["steps_per_min"] = round(n_pl / out["seconds"] * 60, 1) if moving else None
    out["penetration_cm"] = pen
    out["contact_float_cm"] = flo
    out["knee"] = knee
    out["contact_ratio"] = {s: float(M["contacts"][s]["any"].mean()) for s in ("l", "r")}
    if M["loop"]:
        # seam: local pose difference frame N vs 0 (should be 0) and velocity continuity
        rel = P - root[:, None]
        out["seam_pos_cm"] = float(np.abs(rel[-1] - rel[0]).max() * 100)
        # smoothness across the seam: the second difference there against the clip's own
        # 95th-percentile second difference, per joint (<= ~1: the seam is as smooth as the rest)
        acc_in = np.linalg.norm(rel[2:-1] - 2 * rel[1:-2] + rel[:-3], axis=2)
        acc_seam = np.linalg.norm(rel[1] - 2 * rel[0] + rel[-2], axis=1)
        ref = np.maximum(np.percentile(acc_in, 95, axis=0), 0.002)
        out["seam_accel_ratio"] = float((acc_seam / ref).max())
    out["pelvis_height_m"] = [float(pel[:, 2].min()), float(pel[:, 2].max())]
    out["body_penetration_cm"] = float(body_penetration(P).max() * 100)
    if M["loop"] and np.linalg.norm(root[-1, :2] - root[0, :2]) <= 0.05 and P[:, BI["pelvis"], 2].min() - GROUND0 > 0.6:
        out["stand"] = stand_qa(D, P)
    return out, P


STAND_LIMITS = {"pelvis_side_cm": 5.0, "head_side_cm": 6.0, "head_roll_deg": 5.0, "min_rhythm_s": 4.0}


def stand_qa(D, P):
    """Crit round 3 (item 1): a standing loop's sway. Side-to-side ranges of the pelvis and head
    (across the mean heading), the head's world roll, and the dominant period of the pelvis's side
    motion (a regular metronome sway shorter than 4 s reads as an exercise)."""
    F = D.shape[0]
    yaw = float(np.mean(heading(D)))
    lat = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    pl = P[:, BI["pelvis"]] @ lat
    hd = P[:, BI["head"]] @ lat
    hl = np.einsum("tij,j->ti", D[:, BI["head"]], np.array([1.0, 0, 0]))
    roll = np.degrees(np.arcsin(np.clip(hl[:, 2], -1, 1)))
    x = pl - pl.mean()
    per = None
    if F > 16 and np.ptp(x) > 1e-4:
        f = np.abs(np.fft.rfft(x[:-1]))
        fr = np.fft.rfftfreq(F - 1, 1.0 / FPS)
        k = 1 + int(np.argmax(f[1:]))
        per = float(1.0 / fr[k])
    out = {"pelvis_side_cm": round(float(np.ptp(pl)) * 100, 1), "head_side_cm": round(float(np.ptp(hd)) * 100, 1),
           "head_roll_deg": round(float(np.abs(roll).max()), 1), "rhythm_s": round(per, 2) if per else None}
    out["pass"] = bool(out["pelvis_side_cm"] <= STAND_LIMITS["pelvis_side_cm"] and out["head_side_cm"] <= STAND_LIMITS["head_side_cm"]
                       and out["head_roll_deg"] <= STAND_LIMITS["head_roll_deg"] and (per is None or per >= STAND_LIMITS["min_rhythm_s"]))
    return out


# =============================================================================================
# Blender: action, FBX, verification
# =============================================================================================
def local_matrices(D, P, root_yaw):
    F = D.shape[0]
    M = np.zeros((F, NB, 4, 4))
    M[:, :, 3, 3] = 1
    W = np.einsum("tbij,bjk->tbik", D, RREST)
    M[:, :, :3, :3] = W
    M[:, :, :3, 3] = P
    rb = BI["Root"]
    M[:, rb, :3, :3] = rotz(root_yaw) @ RREST[rb]
    Lm = np.zeros_like(M)
    Binv = np.linalg.inv(BREST)
    for b in range(NB):
        p = PAR[b]
        if p < 0:
            Lm[:, b] = Binv[b] @ M[:, b]
        else:
            rel_rest = Binv[p] @ BREST[b]
            Lm[:, b] = np.linalg.inv(rel_rest) @ np.linalg.inv(M[:, p]) @ M[:, b]
    return Lm


def get_ref():
    if "Armature" not in bpy.data.objects:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(PEOPLE, "rig_ref.blend"))
    arm = bpy.data.objects["Armature"]
    assert np.allclose(np.array(arm.matrix_world), np.eye(4), atol=1e-5), "reference armature must be at identity"
    return arm


def build_action(arm, name, Lm):
    F = Lm.shape[0]
    act = bpy.data.actions.get(name)
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new(name)
    arm.animation_data_create()
    frames = np.arange(F, dtype=float)
    for b, n in enumerate(BN):
        pb = arm.pose.bones[n]
        pb.rotation_mode = "QUATERNION"
        q = qcont(m2q(Lm[:, b, :3, :3]))
        loc = Lm[:, b, :3, 3]
        chans = [("rotation_quaternion", q, 4)]
        if n in ("Root", "pelvis") or np.abs(loc).max() > 1e-4:
            chans.append(("location", loc, 3))
        for path, vals, k in chans:
            for i in range(k):
                fc = act.fcurves.new(f'pose.bones["{n}"].{path}', index=i, action_group=n)
                fc.keyframe_points.add(F)
                co = np.empty(2 * F)
                co[0::2] = frames
                co[1::2] = vals[:, i]
                fc.keyframe_points.foreach_set("co", co)
                fc.keyframe_points.foreach_set("interpolation", [1] * F)   # LINEAR
                fc.update()
    arm.animation_data.action = act
    if hasattr(arm.animation_data, "action_slot") and len(getattr(act, "slots", [])):
        arm.animation_data.action_slot = act.slots[0]
    scn = bpy.context.scene
    scn.render.fps, scn.render.fps_base = FPS, 1.0
    scn.frame_start, scn.frame_end = 0, F - 1
    return act


def export_fbx(arm, path):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    o = SPEC["export"]["options"]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE"},
                             add_leaf_bones=o["add_leaf_bones"], apply_scale_options=o["apply_scale_options"],
                             axis_forward=o["axis_forward"], axis_up=o["axis_up"],
                             primary_bone_axis=o["primary_bone_axis"], secondary_bone_axis=o["secondary_bone_axis"],
                             armature_nodetype=o["armature_nodetype"], bake_anim=True,
                             bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False,
                             bake_anim_use_all_actions=False, bake_anim_force_startend_keying=True,
                             bake_anim_step=1.0, bake_anim_simplify_factor=o["bake_anim_simplify_factor"],
                             use_armature_deform_only=False)


def export_ref_skeleton(arm, path):
    """The skeleton source for UE: the reference body skinned to the rig, in rest pose, exported
    with the same settings as the clips (import it first; it creates the people USkeleton)."""
    body = bpy.data.objects["people_ref_body"]
    keep = arm.animation_data.action if arm.animation_data else None
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = arm
    o = SPEC["export"]["options"]
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"},
                             add_leaf_bones=o["add_leaf_bones"], apply_scale_options=o["apply_scale_options"],
                             axis_forward=o["axis_forward"], axis_up=o["axis_up"],
                             primary_bone_axis=o["primary_bone_axis"], secondary_bone_axis=o["secondary_bone_axis"],
                             armature_nodetype=o["armature_nodetype"], bake_anim=False, mesh_smooth_type="FACE",
                             use_mesh_modifiers=True, use_armature_deform_only=False)
    if keep:
        arm.animation_data.action = keep


def verify_fbx(path, P_expect, frames):
    """Re-import the FBX into a scratch scene and compare bone heads with the solver's."""
    main = bpy.context.window.scene if bpy.context.window else bpy.context.scene
    scn = bpy.data.scenes.new("verify")
    bpy.context.window.scene = scn
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False, ignore_leaf_bones=False, anim_offset=0.0)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == "ARMATURE")
    errs = []
    for f in frames:
        scn.frame_set(int(f))
        mw = arm.matrix_world
        for n in ("pelvis", "foot_l", "ball_r", "hand_l", "head", "middle_03_r"):
            pb = arm.pose.bones[n]
            p = np.array(mw @ pb.head)
            errs.append(np.linalg.norm(p - P_expect[f, BI[n]]))
    for o in new:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.window.scene = main
    bpy.data.scenes.remove(scn)
    return float(max(errs))


# =============================================================================================
# preview strip
# =============================================================================================
def make_mat(name, rgb):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    return m


def preview_scene():
    scn = bpy.context.scene
    for n in [o.name for o in bpy.data.objects if o.name.startswith("pv_")]:
        bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.display.shading.light = "STUDIO"
    scn.display.shading.color_type = "MATERIAL"
    scn.display.shading.show_shadows = True
    scn.display.shading.shadow_intensity = 0.5
    scn.display.shading.show_cavity = True
    scn.render.film_transparent = False
    world = bpy.data.worlds.get("pv_w") or bpy.data.worlds.new("pv_w")
    world.color = (0.80, 0.82, 0.84)
    scn.world = world
    scn.render.resolution_x, scn.render.resolution_y = 300, 460
    body = bpy.data.objects["people_ref_body"]
    body.data.materials.clear()
    body.data.materials.append(make_mat("pv_skin", (0.78, 0.66, 0.56)))
    cam = bpy.data.objects.new("pv_cam", bpy.data.cameras.new("pv_cam"))
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 2.3
    cam.data.clip_end = 100
    return scn, cam


def add_grid(cx, cy, size=12.0, step=0.25):
    """Floor grid: thin lines every 25 cm, thicker every metre, as one mesh."""
    import bmesh
    me = bpy.data.meshes.new("pv_grid")
    bm = bmesh.new()
    n = int(size / step)
    x0, y0 = math.floor(cx) - size / 2, math.floor(cy) - size / 2
    for i in range(n + 1):
        w = 0.012 if i % 4 == 0 else 0.004
        for axis in (0, 1):
            c = (x0 if axis == 0 else y0) + i * step
            if axis == 0:
                vs = [(c - w, y0, 0), (c + w, y0, 0), (c + w, y0 + size, 0), (c - w, y0 + size, 0)]
            else:
                vs = [(x0, c - w, 0), (x0 + size, c - w, 0), (x0 + size, c + w, 0), (x0, c + w, 0)]
            bm.faces.new([bm.verts.new((x, y, GROUND0 + 0.0005)) for (x, y, _z) in vs])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("pv_grid", me)
    me.materials.append(make_mat("pv_gridm", (0.35, 0.37, 0.36)))
    bpy.context.scene.collection.objects.link(ob)
    # floor plane under it
    me2 = bpy.data.meshes.new("pv_floor")
    me2.from_pydata([(x0, y0, GROUND0 - 0.001), (x0 + size, y0, GROUND0 - 0.001), (x0 + size, y0 + size, GROUND0 - 0.001),
                     (x0, y0 + size, GROUND0 - 0.001)], [], [(0, 1, 2, 3)])
    fl = bpy.data.objects.new("pv_floor", me2)
    me2.materials.append(make_mat("pv_floorm", (0.70, 0.71, 0.68)))
    bpy.context.scene.collection.objects.link(fl)


def add_trace(name, pts, rgb, radius=0.006):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1)
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(make_mat(name + "_m", rgb))
    bpy.context.scene.collection.objects.link(ob)


def add_marker(name, p, rgb, r=0.022):
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=r, depth=0.004, location=(p[0], p[1], GROUND0 + 0.002))
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(make_mat(name.rsplit("_", 1)[0] + "_mm", rgb))


def render_strip(arm, name, M, P, met, out_png, ntiles=10, title="", props=(), views=None):
    scn, cam = preview_scene()
    pparts = [(build_prop_preview(tr), tr) for tr in props]
    F = M["D"].shape[0]
    root = M["root"]
    cx = float(np.mean(P[:, BI["pelvis"], 0]))
    add_grid(cx, float(np.mean(P[:, BI["pelvis"], 1])), size=max(12.0, float(np.ptp(P[:, BI["pelvis"], 1])) + 8))
    col = {"l": (0.15, 0.35, 0.95), "r": (0.95, 0.25, 0.15)}
    for s in ("l", "r"):
        heel, ball, toe = contact_points(M["D"], P, s)
        add_trace(f"pv_trace_ball_{s}", ball + np.array([0, 0, 0.003]), col[s])
        add_trace(f"pv_trace_heel_{s}", heel + np.array([0, 0, 0.003]), tuple(0.5 + 0.5 * c for c in col[s]), 0.004)
        for k, (i0, i1) in enumerate(spans(M["contacts"][s]["any"])):
            pick = ball if M["contacts"][s]["ball"][i0:i1].any() else heel
            j = i0 + int(np.argmax(M["contacts"][s]["ball"][i0:i1])) if pick is ball else i0
            add_marker(f"pv_mk_{s}_{k}", pick[j], col[s])
    loop = M["loop"]
    idx = np.linspace(0, F - 1 - (1 if loop else 0), ntiles).round().astype(int)
    rows = []
    tmp = os.path.join(bpy.app.tempdir or "/tmp", f"pv_{name}.png")
    tiles_meta = []
    span_y = float(np.ptp(P[:, BI["pelvis"], 1]))
    for view in (views or ("side", "front")):
        row = []
        for i in idx:
            scn.frame_set(int(i))
            for parts, tr in pparts:
                pose_prop_preview(parts, tr, int(i))
            pc = P[i, BI["pelvis"]]
            if loop and span_y > 0.5:
                fy, fz = pc[1], GROUND0 + 0.92          # travelling loop: follow the root
                cam.data.ortho_scale = 2.3
            else:
                # held camera on the whole clip's extent, so a planted foot stays put on screen
                body = [b for b in range(NB) if BN[b] != "Root"]
                ys, zs = P[:, body, 1], P[:, body, 2]
                fy = float((ys.min() + ys.max()) / 2)
                aspect = scn.render.resolution_x / scn.render.resolution_y     # ortho_scale spans the height
                ext = max((float(ys.max() - ys.min()) + 0.4) / aspect, float(zs.max() - GROUND0) + 0.3, 2.3)
                cam.data.ortho_scale = ext
                fz = GROUND0 - 0.12 + ext / 2
            if view == "side":
                cam.location = (cx - 8, fy, fz)
                cam.rotation_euler = (math.radians(90), 0, math.radians(-90))
            elif view == "front0":
                cam.location = (cx, fy - 8, fz)
                cam.rotation_euler = (math.radians(90), 0, 0)
            else:
                cam.location = (cx + 5.6, fy - 5.6, fz)
                cam.rotation_euler = (math.radians(90), 0, math.radians(45))
            scn.render.filepath = tmp
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(tmp)
            px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1, :, :3]
            bpy.data.images.remove(img)
            row.append(px)
            if view == "side":
                tiles_meta.append({"frame": int(i), "t": round(i / FPS, 2),
                                   "cl": bool(M["contacts"]["l"]["any"][i]), "cr": bool(M["contacts"]["r"]["any"][i])})
        rows.append(np.concatenate(row, axis=1))
    sheet = np.concatenate(rows, axis=0)
    raw = out_png + ".raw.npy"
    np.save(raw, (np.clip(sheet, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    # per-frame foot heights for the graph
    graph = {}
    for s in ("l", "r"):
        heel, ball, toe = contact_points(M["D"], P, s)
        graph[s] = {"heel": (heel[:, 2] - GROUND0).tolist(), "ball": (ball[:, 2] - GROUND0).tolist(),
                    "contact": M["contacts"][s]["any"].astype(int).tolist()}
    meta = {"name": name, "title": title, "tiles": tiles_meta, "metrics": met, "graph": graph, "loop": loop}
    json.dump(meta, open(out_png + ".meta.json", "w"))
    r = subprocess.run(["python3", "-I", os.path.join(HERE, "anim_sheet.py"), raw, out_png + ".meta.json", out_png],
                       capture_output=True, text=True)
    if r.returncode:
        log("sheet compose failed:", r.stderr[-800:])
    for f in (raw, out_png + ".meta.json"):
        if os.path.exists(f):
            os.remove(f)
    for n in [o.name for o in bpy.data.objects if o.name.startswith("pv_")]:
        bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)


# =============================================================================================
# overview of a raw take (for picking trims)
# =============================================================================================
def overview(path):
    src = Source(os.path.join(DL, path) if not os.path.isabs(path) else path)
    M = retarget_take(src)
    fps = M["fps"]
    a = ARGS.start or 0.0
    b = ARGS.end or (src.n - 1) / fps
    times = np.arange(a, b + 1e-6, ARGS.every)
    O = resample(M, times * fps)
    F = len(times)
    O["fps"] = 1.0 / ARGS.every
    yaw0 = heading(O["D"][:1])[0]
    O = rotate_about_z(O, -yaw0, (0, 0))
    root = np.zeros((F, 3))
    P = fk(O["D"], O["pel"], root, np.zeros(F))
    arm = get_ref()
    Lm = local_matrices(O["D"], P, np.zeros(F))
    build_action(arm, "overview", Lm)
    scn, cam = preview_scene()
    add_grid(0, 0, size=30)
    scn.render.resolution_x, scn.render.resolution_y = 220, 330
    cam.data.ortho_scale = 2.6
    tmp = os.path.join(bpy.app.tempdir or "/tmp", "ov.png")
    tiles = []
    for i in range(F):
        scn.frame_set(i)
        pc = P[i, BI["pelvis"]]
        cam.location = (pc[0] + 5.6, pc[1] - 5.6, GROUND0 + 0.95)
        cam.rotation_euler = (math.radians(90), 0, math.radians(45))
        scn.render.filepath = tmp
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(tmp)
        px = np.array(img.pixels[:]).reshape(img.size[1], img.size[0], 4)[::-1, :, :3]
        bpy.data.images.remove(img)
        tiles.append(px)
    raw = (ARGS.out or "/tmp/ov.png") + ".raw.npy"
    np.save(raw, (np.clip(np.stack(tiles), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8))
    json.dump({"times": times.tolist(), "title": os.path.basename(path) + f"  ({src.kind}, {src.n / fps:.1f} s)"},
              open(raw + ".json", "w"))
    subprocess.run(["python3", "-I", os.path.join(HERE, "anim_sheet.py"), "--overview", raw, raw + ".json",
                    ARGS.out or "/tmp/ov.png"])
    os.remove(raw)
    os.remove(raw + ".json")
    log("overview", ARGS.out, M["stats"])


# =============================================================================================
# crit round 2: arm IK, hand sockets, props, and authored layers (all in the clip's final space:
# they run after the foot lock and the root bake, so they never disturb the feet)
# =============================================================================================
CHILDREN = {b: [c for c in range(NB) if PAR[c] == b] for b in range(NB)}


def subtree(b):
    out, st = [], [b]
    while st:
        x = st.pop()
        out.append(x)
        st.extend(CHILDREN[x])
    return out


SUBTREE = {b: np.array(subtree(b)) for b in range(NB)}


def rotate_subtree(D, b, R):
    """Rotate bone b and everything below it by the world rotation(s) R (about b's head)."""
    idx = SUBTREE[b]
    D[:, idx] = np.einsum("tij,tbjk->tbik", np.broadcast_to(R, (D.shape[0], 3, 3)), D[:, idx])
    return D


def _palm(s):
    hand = H("hand_" + s)
    side = 1 if s == "l" else -1
    along = nrm(H("middle_01_" + s) - hand)
    pn = nrm(np.cross(along, H("index_01_" + s) - H("pinky_01_" + s)))
    if (pn @ np.array([-side, 0, -0.6])) < 0:
        pn = -pn
    across = H("pinky_01_" + s) - H("index_01_" + s)              # index -> pinky: the grip axis
    across = nrm(across - (across @ pn) * pn)
    fist = 0.35 * hand + 0.65 * H("middle_01_" + s) + 0.028 * pn   # where a pole passes through the fist
    return {"pn": pn, "across": across, "along": along, "fist": fist, "off": fist - hand,
            "F": frame(across, pn), "G": frame(along, pn)}


PALM = {s: _palm(s) for s in ("l", "r")}
L_UA = {s: float(np.linalg.norm(H("lowerarm_" + s) - H("upperarm_" + s))) for s in ("l", "r")}
L_LA = {s: float(np.linalg.norm(H("hand_" + s) - H("lowerarm_" + s))) for s in ("l", "r")}
ARM_HINGE0 = {s: F0["upperarm_" + s][:, 1] for s in ("l", "r")}
# the mouth, relative to the head joint at rest (the head joint sits at the skull base)
MOUTH_OFF = np.array([0.0, -0.105, -0.005])


def socket_rest(s):
    """hand_<s>_prop at rest, armature space: origin at the fist centre (where a pole passes through
    the closed hand), X = the grip axis (index -> little finger), Y = the palm normal (into the grip),
    Z = X x Y."""
    M = np.eye(4)
    M[:3, :3] = PALM[s]["F"]
    M[:3, 3] = PALM[s]["fist"]
    return M


def socket_frames(D, P, s):
    """World socket transforms (F,4,4) of hand s."""
    hb = BI["hand_" + s]
    F = D.shape[0]
    W = np.zeros((F, 4, 4))
    W[:, 3, 3] = 1
    W[:, :3, :3] = D[:, hb] @ PALM[s]["F"]
    W[:, :3, 3] = P[:, hb] + np.einsum("tij,j->ti", D[:, hb], PALM[s]["off"])
    return W


def solve_arm(D, pel, root, s, wrist_tgt, w, hand_rot=None, clav=True):
    """Two-bone arm IK: the wrist of arm s reaches wrist_tgt (F,3) with weight w (F,); the elbow keeps
    its bend plane; hand_rot (F,3,3 world deltas) sets the hand's orientation (else it keeps its pose
    relative to the forearm). The clavicle lifts and reaches a little when the target is far. The
    fingers ride on the hand."""
    F = D.shape[0]
    D = D.copy()
    w = np.clip(np.broadcast_to(np.asarray(w, float), (F,)), 0, 1)
    ub, lb, hb, cb = BI["upperarm_" + s], BI["lowerarm_" + s], BI["hand_" + s], BI["clavicle_" + s]
    zero = np.zeros(F)
    P = fk(D, pel, root, zero)
    L = L_UA[s] + L_LA[s]
    if clav:
        sh, cl = P[:, ub], P[:, cb]
        tgt = P[:, hb] + w[:, None] * (wrist_tgt - P[:, hb])
        ex = np.clip(np.linalg.norm(tgt - sh, axis=1) - 0.95 * L, 0, 0.10)
        if ex.max() > 1e-4:
            v0 = sh - cl
            v1 = v0 + nrm(tgt - sh) * ex[:, None] * 0.85
            v1 = nrm(v1) * np.linalg.norm(v0, axis=1, keepdims=True)
            D = rotate_subtree(D, cb, rot_between(v0, v1))
            P = fk(D, pel, root, zero)
    sh, el, wr = P[:, ub], P[:, lb], P[:, hb]
    tgt = wr + w[:, None] * (wrist_tgt - wr)
    hint = np.einsum("tij,j->ti", D[:, ub], ARM_HINGE0[s])
    nk, reached = two_bone_ik(sh, el, wr, tgt, L_UA[s], L_LA[s], soft=0.995, hint=hint)
    R1 = rot_between(el - sh, nk - sh)
    ca = np.einsum("tij,tj->ti", R1, wr - el)
    R2 = rot_between(ca, reached - nk)
    Dh_old = D[:, hb].copy()
    R21 = R2 @ R1
    D[:, ub] = R1 @ D[:, ub]
    D[:, lb] = R21 @ D[:, lb]
    Dh = R21 @ Dh_old
    if hand_rot is not None:
        Dh = lslerp(Dh, hand_rot, w)
    rel = Dh @ np.transpose(Dh_old, (0, 2, 1))
    for b in SUBTREE[hb]:
        D[:, b] = rel @ D[:, b]
    return D


def hand_grip_rot(Dh, s, a, sign):
    """Hand world delta that lays the grip axis along sign*a, the palm turned as little as possible."""
    X = sign * nrm(a)
    pn = np.einsum("tij,j->ti", Dh, PALM[s]["pn"])
    Y = nrm(pn - (pn * X).sum(1, keepdims=True) * X)
    Fd = np.stack([X, Y, np.cross(X, Y)], -1)
    return Fd @ PALM[s]["F"].T


def grip_to(C, s, g, a, w, sign=None):
    """Close hand s round a pole of axis a (F,3) at point g (F,3). Returns the sign used."""
    D = C["D"]
    Dh = D[:, BI["hand_" + s]]
    if sign is None:
        ac = np.einsum("tij,j->ti", Dh, PALM[s]["across"])
        m = ((ac * nrm(a)).sum(1) * np.maximum(w, 1e-3)).sum()
        sign = 1.0 if m >= 0 else -1.0
    Rh = hand_grip_rot(Dh, s, a, sign)
    wrist = g - np.einsum("tij,j->ti", Rh, PALM[s]["off"])
    C["D"] = solve_arm(D, C["pel"], C["root"], s, wrist, w, Rh)
    return sign


def seq_smooth(x, sigma_s, loop):
    if sigma_s <= 0:
        return x
    sg = sigma_s * FPS
    if loop:
        # a travelling loop drifts by (x[-1]-x[0]) per pass: smooth the periodic part only
        n = len(x) - 1
        tr = (np.arange(n + 1) / n).reshape((-1,) + (1,) * (x.ndim - 1)) * (x[-1] - x[0])
        y = gauss_smooth((x - tr)[:-1], sg, wrap=True)
        y = np.concatenate([y, y[:1]]) + tr
        return y
    return gauss_smooth(x, sg)


def body_frames(C, kind, smooth=0.0):
    """Origin (F,3) and axes (F,3,3; columns = the figure's left, forward, up) of a body frame:
    'chest' (between the shoulders, oriented by spine_03), 'pelvis', or 'heading' (on the ground
    under the pelvis, turned with the body's heading only)."""
    D, pel = C["D"], C["pel"]
    F = D.shape[0]
    P = fk(D, pel, C["root"], np.zeros(F))
    loop = bool(C.get("loop"))
    if kind == "heading":
        yaw = seq_smooth(heading(D), max(smooth, 0.3), loop)
        Lx = np.stack([np.cos(yaw), np.sin(yaw), 0 * yaw], 1)
        U = np.broadcast_to(UP, (F, 3)).copy()
        org = pel.copy()
        org[:, 2] = GROUND0
    else:
        if kind == "chest":
            b, up0 = BI["spine_03"], nrm(H("neck_01") - H("spine_03"))
            org = 0.5 * (P[:, BI["upperarm_l"]] + P[:, BI["upperarm_r"]])
        else:
            b, up0 = BI["pelvis"], nrm(H("spine_01") - H("pelvis"))
            org = P[:, BI["pelvis"]]
        Lx = np.einsum("tij,j->ti", D[:, b], np.array([1.0, 0, 0]))
        U = np.einsum("tij,j->ti", D[:, b], up0)
    org = seq_smooth(org, smooth, loop)
    Lx, U = seq_smooth(Lx, smooth, loop), seq_smooth(U, smooth, loop)
    Fw = nrm(np.cross(Lx, U))
    Lx = nrm(Lx)
    U = np.cross(Fw, Lx)
    return org, np.stack([Lx, Fw, U], -1), P


def mat4(R, p):
    F = R.shape[0]
    M = np.zeros((F, 4, 4))
    M[:, :3, :3] = R
    M[:, :3, 3] = p
    M[:, 3, 3] = 1
    return M


FLIP_Y = np.diag([-1.0, 1.0, -1.0, 1.0])     # 180 deg about the socket's Y: the grip axis reversed


def other(s):
    return "l" if s == "r" else "r"


def place_props(C, clip):
    """Author the clip round its props (crit round 2): each prop spec places a prop in a body frame
    (or on the ground, on a whirl, on a rope line), the hands are IK'd onto it, and the prop's
    per-frame transform is recorded (world here; root space in anims.json)."""
    specs = clip.get("props") or []
    F = C["D"].shape[0]
    ts = np.arange(F) / FPS
    out = []
    for sp in specs:
        kind, pid, hand = sp["place"], sp["id"], sp.get("hand", "r")
        if hand == "auto_low":       # the hand that carries the load hangs lower
            P0 = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            hand = min(("l", "r"), key=lambda s_: P0[:, BI["hand_" + s_], 2].mean())
        w = envelope(ts, sp["env"]) if "env" in sp else np.ones(F)
        tr = {"id": pid, "hand": hand, "socket": f"hand_{hand}_prop", "place": kind, "grips": {hand: 0.0},
              "shape": sp.get("shape", "grip2"), "w": w, "attached": np.ones(F, bool), "extra": {}}
        if kind in ("chest", "pelvis", "heading", "ground"):
            org, R, _ = body_frames(C, "heading" if kind == "ground" else kind, sp.get("smooth", 0.12))
            Ra = R if not sp.get("axis_frame") else body_frames(C, sp["axis_frame"], sp.get("smooth", 0.12))[1]
            a = nrm(np.einsum("tij,j->ti", Ra, np.array(sp["axis"], float)))
            if kind == "ground":
                base = org + np.einsum("tij,j->ti", R, np.array([sp["base"][0], sp["base"][1], 0.0]))
                base[:, 2] = GROUND0
                g = base + a * ((sp["grip_h"] - GROUND0) / np.maximum(a[:, 2:3], 0.2))
            else:
                g = org + np.einsum("tij,j->ti", R, np.array(sp["grip"], float))
            sign = grip_to(C, hand, g, a, w, sp.get("sign"))
            if sp.get("second") is not None:
                o = other(hand)
                w2 = w * (envelope(ts, sp["second_env"]) if "second_env" in sp else 1.0)
                grip_to(C, o, g + a * sp["second"], a, w2, sp.get("sign2"))
                tr["grips"][o] = sp["second"]
                tr["w_" + o] = w2
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            rel = (np.eye(4) if sign > 0 else FLIP_Y)
            if sp.get("butt_m") is not None:
                # crit round 3: the hand is butt_m from the pole's foot (the mesh origin is the usual grip,
                # POLE_GRIP_M from the foot): the pole slides back along its axis in the socket
                T_ = np.eye(4)
                T_[0, 3] = -(sp["butt_m"] - POLE_GRIP_M)
                rel = rel @ T_
                tr["butt_m"] = sp["butt_m"]
            tr["W"] = socket_frames(C["D"], P, hand) @ rel
            tr["rel"] = rel
        elif kind == "planted":
            planted_pole(C, sp, tr, w)
        elif kind == "socket":
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            tr["W"] = socket_frames(C["D"], P, hand)
            tr["rel"] = np.eye(4)
        elif kind == "hang":
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            Ws = socket_frames(C["D"], P, hand)
            yaw = seq_smooth(heading(C["D"]), 0.3, bool(C.get("loop")))
            tr["W"] = mat4(rotz(yaw), Ws[:, :3, 3])
            tr["rel"] = None
        elif kind == "horn":
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            hd = BI["head"]
            mouth = P[:, hd] + np.einsum("tij,j->ti", C["D"][:, hd], MOUTH_OFF)
            fw = np.einsum("tij,j->ti", C["D"][:, hd], TGT_FWD)
            upv = np.einsum("tij,j->ti", C["D"][:, hd], nrm(T("head") - H("head")))
            ang = math.radians(sp.get("tilt", 18))
            a = nrm(fw * math.cos(ang) + upv * math.sin(ang))
            g = mouth + a * sp.get("reach", 0.12)
            sign = grip_to(C, hand, g, a, w, sp.get("sign"))
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            rel = np.eye(4) if sign > 0 else FLIP_Y
            tr["W"] = socket_frames(C["D"], P, hand) @ rel
            tr["rel"] = rel
        elif kind == "whirl":
            whirl_net(C, sp, tr, w)
        elif kind == "between":
            P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
            fl = socket_frames(C["D"], P, "l")[:, :3, 3]
            fr = socket_frames(C["D"], P, "r")[:, :3, 3]
            mid = 0.5 * (fl + fr)
            yaw = heading(C["D"])
            tr["W"] = mat4(rotz(yaw), mid)
            tr["grips"] = {"l": 0.0, "r": 0.0}
            tr["rel"] = None
            release_flight(C, sp, tr, mid, ("l", "r"))
        elif kind == "rope":
            rope_hands(C, sp, tr, w)
        elif kind == "cane":
            cane(C, sp, tr, w)
        out.append(tr)
        sh = sp.get("shape", "grip2")
        if sh:
            for s_ in ([hand] + [k for k in tr["grips"] if k != hand]):
                ww = tr.get("w_" + s_, w)
                if kind in ("between",):
                    ww = w * tr["attached"]
                apply_hand(C, s_, sh, ww)
    return out


POLE_GRIP_M = 0.75        # the fleyg pole mesh origin (its usual grip) from the foot of the shaft


def planted_pole(C, sp, tr, w):
    """Crit round 3 (item 5): a pole standing on its foot beside the man, held in his hand. The foot is
    planted on the ground (heading frame `base` [left, fwd], fixed for an in-place loop); the grip
    rides with the body (chest frame `grip` [left, fwd, up], lightly smoothed) and the pole leans from
    its planted foot to the hand - the pole follows the body's small sway instead of the arm being
    stretched to a pole fixed in space. The prop track is exact per frame (foot pinned); the socket
    offset is the median."""
    F = C["D"].shape[0]
    hand = tr["hand"]
    org_h, Rh, _ = body_frames(C, "heading", 2.0)
    base = org_h + np.einsum("tij,j->ti", Rh, np.array([sp["base"][0], sp["base"][1], 0.0]))
    if C.get("loop") and np.linalg.norm(C["root"][-1, :2] - C["root"][0, :2]) < 0.05:
        base[:] = base.mean(0)
    base[:, 2] = GROUND0
    co, cR, _ = body_frames(C, sp.get("frame", "chest"), sp.get("smooth", 0.3))
    g = co + np.einsum("tij,j->ti", cR, np.array(sp["grip"], float))
    a = nrm(g - base)
    d = np.linalg.norm(g - base, axis=1)
    sign = grip_to(C, hand, g, a, w, sp.get("sign"))
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    rel = np.eye(4) if sign > 0 else FLIP_Y
    T_ = np.eye(4)
    T_[0, 3] = -(float(np.median(d)) - POLE_GRIP_M)
    Ws = socket_frames(C["D"], P, hand) @ rel
    W = Ws.copy()
    W[:, :3, 3] = base + a * POLE_GRIP_M
    tr["W"] = W
    tr["rel"] = rel @ T_
    tr["butt_m"] = round(float(np.median(d)), 3)
    tr["extra"]["foot"] = base
    tr["planted"] = True


def release_flight(C, sp, tr, carried, hands):
    """Release: the frame of peak hand speed after release_after (s); then the prop flies on (visual
    only: the game spawns its projectile at the Release notify)."""
    F = C["D"].shape[0]
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    v = 0
    for s in hands:
        hp = P[:, BI["hand_" + s]]
        v = v + gauss_smooth(np.linalg.norm(np.gradient(hp, axis=0), axis=1) * FPS, 1.0)
    v = v / len(hands)
    i0 = int(sp.get("release_after", 0) * FPS)
    i = i0 + int(np.argmax(v[i0:])) if i0 < F - 1 else F - 1
    vel = np.gradient(carried, axis=0)[i] * FPS
    sp_ = float(np.linalg.norm(vel))
    d = nrm(vel)
    spd = sp.get("fly_speed", max(sp_ * 1.6, 8.0))
    W = tr["W"].copy()
    for k in range(i + 1, F):
        t = (k - i) / FPS
        W[k, :3, 3] = carried[i] + d * spd * t + np.array([0, 0, -4.9 * t * t])
    tr["W"] = W
    tr["attached"] = np.arange(F) <= i
    tr["release_frame"] = int(i)
    tr["release_speed_mps"] = round(sp_, 2)
    hv = 0.0
    for s in hands:
        hv = max(hv, float(np.linalg.norm(np.gradient(P[:, BI["hand_" + s]], axis=0)[i]) * FPS))
    tr["release_hand_speed_mps"] = round(hv, 2)


def whirl_net(C, sp, tr, w):
    """The hand-net's wind-up (IMPL_M2 C4: 0.8 s, the whirr): the folded net swung round on its cord
    over the head `turns` times, accelerating, then the overhand release from the capture."""
    F = C["D"].shape[0]
    hand = tr["hand"]
    t0, t1 = sp["t0"], sp["t1"]
    if sp.get("body_deg"):
        # crit round 3: the body works the whirl - the chest turns with each turn of the forearm and the
        # weight rocks (the capture's own wind-up and step carry the throw that follows)
        ts0 = np.arange(F) / FPS
        u0 = np.clip((ts0 - t0) / (t1 - t0), 0, 1)
        ph0 = 2 * math.pi * sp.get("turns", 2) * (0.4 * u0 * u0 + 0.6 * u0 - 1.0)
        ww = w * (ts0 <= t1 + 0.1)
        osc = np.radians(sp["body_deg"]) * np.sin(ph0 + sp.get("body_phase", 0.0)) * ww
        C["D"] = rotate_subtree(C["D"], BI["spine_02"], rotz(osc))
        C["D"] = rotate_subtree(C["D"], BI["head"], rotz(-0.7 * osc))
    org, R, P = body_frames(C, "chest", 0.15)
    c = org + np.einsum("tij,j->ti", R, np.array(sp.get("centre", [-0.10, 0.06, 0.55]), float))
    n = nrm(np.einsum("tij,j->ti", R, np.array([0.0, 0.18, 1.0])))
    Ws = socket_frames(C["D"], P, hand)
    i1 = min(F - 1, int(round(t1 * FPS)))
    v1 = Ws[i1, :3, 3] - c[i1]
    e1 = nrm(v1 - (v1 @ n[i1]) * n[i1])
    ts = np.arange(F) / FPS
    u = np.clip((ts - t0) / (t1 - t0), 0, 1)
    turns = sp.get("turns", 2)
    phi = 2 * math.pi * turns * (0.4 * u * u + 0.6 * u - 1.0)
    e1t = nrm(e1[None] - (e1[None] * n).sum(1, keepdims=True) * n)
    e2t = np.cross(n, e1t)
    r = sp.get("radius", 0.2)
    fist = c + r * (np.cos(phi)[:, None] * e1t + np.sin(phi)[:, None] * e2t)
    wrist = fist - np.einsum("tij,j->ti", C["D"][:, BI["hand_" + hand]], PALM[hand]["off"])
    C["D"] = solve_arm(C["D"], C["pel"], C["root"], hand, wrist, w)
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    Ws = socket_frames(C["D"], P, hand)
    fp = Ws[:, :3, 3]
    lag = math.radians(55)
    rad = np.cos(phi - lag)[:, None] * e1t + np.sin(phi - lag)[:, None] * e2t
    cord = sp.get("cord", 0.45)
    vel = np.gradient(fp, axis=0) * FPS
    trail = -nrm(vel + 1e-6)
    hang = np.broadcast_to(np.array([0, 0, -1.0]), (F, 3))
    sw = np.clip(w * 1.4, 0, 1)[:, None]
    post = (ts > t1)[:, None]
    dirv = np.where(post, nrm(0.6 * trail + 0.4 * hang), nrm(sw * (rad + 0.35 * hang) + (1 - sw) * hang))
    pre = (ts < t0 + 0.3)[:, None]
    ceff = np.where(post, cord, np.where(pre, 0.07 + (cord - 0.07) * sw, cord))
    bundle = fp + ceff * dirv
    yaw = heading(C["D"])
    tr["W"] = mat4(rotz(yaw), bundle)
    tr["rel"] = None
    tr["extra"]["cord_from"] = fp
    sp2 = dict(sp)
    sp2.setdefault("release_after", t1)
    release_flight(C, sp2, tr, bundle, (hand,))
    tr["whirl"] = {"t0": t0, "t1": t1, "turns": turns, "radius_m": r, "cord_m": cord}


def rope_hands(C, sp, tr, w):
    """A rope to an anchor ahead (heading frame [left, fwd, up]); both fists are brought onto the line
    from the anchor through the capture's mean fist."""
    F = C["D"].shape[0]
    org, R, P = body_frames(C, "heading", 1.0)
    A = org + np.einsum("tij,j->ti", R, np.array(sp["anchor"], float))
    fl = socket_frames(C["D"], P, "l")[:, :3, 3]
    fr = socket_frames(C["D"], P, "r")[:, :3, 3]
    mid = 0.5 * (fl + fr)
    d = nrm(mid - A)
    if sp.get("haul"):
        # hand over hand: each hand reaches out along the rope, grips, draws it in to the belly, lets go
        # and reaches again, the two hands half a cycle apart (the period divides the loop exactly)
        hl = sp["haul"]
        T_ = (F - 1) / FPS
        per = T_ / max(1, round(T_ / hl.get("period", 1.7)))
        co, cR, _ = body_frames(C, "chest", 0.3)
        Q = co + np.einsum("tij,j->ti", cR, np.array(hl.get("chest", [0.0, 0.22, -0.42]), float))
        d = nrm(A - Q)
        ts = np.arange(F) / FPS
        sf, sn = hl.get("far", 0.62), hl.get("near", 0.16)
        tr["haul_period_s"] = round(per, 3)
        for s, ph in (("l", 0.0), ("r", 0.5)):
            u = (ts / per + ph) % 1.0
            pull = u < 0.6
            v = np.where(pull, u / 0.6, (u - 0.6) / 0.4)
            dist = np.where(pull, sf - (sf - sn) * smoothstep(v), sn + (sf - sn) * smoothstep(v))
            lift = np.where(pull, 0.0, 0.07 * np.sin(math.pi * v))
            g = Q + d * dist[:, None] + UP[None] * lift[:, None]
            grip_to(C, s, g, -d, w)
            tr["w_" + s] = np.where(pull, 1.0, 1 - 0.75 * np.sin(math.pi * v))
        tr["grips"] = {"l": None, "r": None}
    else:
        for s, f in (("l", fl), ("r", fr)):
            g = A + d * ((f - A) * d).sum(1, keepdims=True)
            grip_to(C, s, g, d, w)
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    fl = socket_frames(C["D"], P, "l")[:, :3, 3]
    fr = socket_frames(C["D"], P, "r")[:, :3, 3]
    near = np.where(((fl - A) ** 2).sum(1, keepdims=True) < ((fr - A) ** 2).sum(1, keepdims=True), fl, fr)
    X = nrm(A - near)
    Y = nrm(np.cross(UP, X))
    tr["W"] = mat4(np.stack([X, Y, np.cross(X, Y)], -1), near)
    tr["rel"] = None
    tr["grips"] = {"l": None, "r": None}
    tr["extra"]["anchor"] = A
    tr["extra"]["fists"] = (fl, fr)


def cane(C, sp, tr, w):
    """A walking stick in hand s: its tip is planted beside and ahead of the stepping foot (`foot`)
    while that foot is down, swung forward between; the fist is kept at the stick's length from the
    tip (arm IK), the grip axis along the stick."""
    F = C["D"].shape[0]
    hand = tr["hand"]
    loop = bool(C.get("loop"))
    org, R, P = body_frames(C, "heading", 0.3)
    fist = socket_frames(C["D"], P, hand)[:, :3, 3]
    off = np.einsum("tij,j->ti", R, np.array([sp.get("out", -0.10), sp.get("fwd", 0.16), 0.0]))
    want = fist + off
    want[:, 2] = GROUND0
    mask = C["contacts"][sp.get("foot", "l")]["any"].astype(bool)
    N = F - 1 if loop else F
    disp = (C["root"][-1] - C["root"][0]) * np.array([1, 1, 0]) if loop else np.zeros(3)
    if loop:      # three back-to-back copies, keep the middle
        m3 = np.concatenate([mask[:N]] * 3)
        w3 = np.concatenate([want[:N] - disp, want[:N], want[:N] + disp])
    else:
        m3, w3 = mask, want
    n3 = len(m3)
    tip = w3.copy()
    sps = spans(m3)
    anchors = [(a, b, w3[a].copy()) for a, b in sps]
    for k, (a, b, p) in enumerate(anchors):
        tip[a:b] = p
        nxt = anchors[k + 1] if k + 1 < len(anchors) else None
        if nxt is not None:
            a2 = nxt[0]
            for t in range(b, a2):
                uu = (t - b + 1) / (a2 - b + 1)
                q = p + smoothstep(uu) * (nxt[2] - p)
                q[2] = GROUND0 + 0.07 * math.sin(math.pi * uu)
                tip[t] = q
    if sps:
        tip[:sps[0][0]] = anchors[0][2]
        tip[sps[-1][1]:] = anchors[-1][2]
    if loop:
        tip = np.concatenate([tip[N:2 * N], tip[N:N + 1] + disp])
    Lc = sp.get("len") or float(np.median(np.linalg.norm(fist - tip, axis=1)))
    a = nrm(tip - fist)
    g = tip - a * Lc
    grip_to(C, hand, g, a, w, 1.0)
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    tr["W"] = socket_frames(C["D"], P, hand)
    tr["rel"] = np.eye(4)
    tr["extra"]["tip"] = tip
    tr["len_m"] = round(Lc, 3)


# ---------------------------------------------------------------------------------- body layers
def palm_down(C, side, w):
    """Turn the hand (forearm and wrist sharing the twist) so the palm faces the ground: a point with
    the palm down reads as an alarm, palm up as 'presenting'."""
    D = C["D"]
    F = D.shape[0]
    P = fk(D, C["pel"], C["root"], np.zeros(F))
    lb, hb = BI["lowerarm_" + side], BI["hand_" + side]
    u = nrm(P[:, hb] - P[:, lb])
    pn = np.einsum("tij,j->ti", D[:, hb], PALM[side]["pn"])
    dn = np.broadcast_to(np.array([0, 0, -1.0]), (F, 3))
    pp = nrm(pn - (pn * u).sum(1, keepdims=True) * u)
    dp = nrm(dn - (dn * u).sum(1, keepdims=True) * u)
    ang = np.arctan2((np.cross(pp, dp) * u).sum(1), (pp * dp).sum(1))
    ang = np.clip(ang, -math.radians(110), math.radians(110)) * w
    D = rotate_subtree(D, lb, axis_angle(u, 0.5 * ang))
    D = rotate_subtree(D, hb, axis_angle(u, 0.5 * ang))
    C["D"] = D
    return C


def arm_targets(C, spec):
    """Arm placements in the body's own frame (lying or standing): spec {side: where, ...} with
    where in side|chest|head|thigh, and an env."""
    F = C["D"].shape[0]
    ts = np.arange(F) / FPS
    w = envelope(ts, spec["env"]) if "env" in spec else np.ones(F)
    if spec.get("other"):            # the hand that is not pointing (point_side set by the hands layer)
        spec = dict(spec)
        spec[other(C.get("point_side", "r"))] = spec["other"]
    for s in ("l", "r"):
        where = spec.get(s)
        if not where:
            continue
        D = C["D"]
        P = fk(D, C["pel"], C["root"], np.zeros(F))
        sg = 1.0 if s == "l" else -1.0
        u = nrm(P[:, BI["neck_01"]] - P[:, BI["pelvis"]])
        lat = np.einsum("tij,j->ti", D[:, BI["pelvis"]], np.array([1.0, 0, 0]))
        lat = nrm(lat - (lat * u).sum(1, keepdims=True) * u)
        f = np.cross(lat, u)
        if where == "side":
            tgt = P[:, BI["pelvis"]] + lat * sg * 0.27 + u * 0.02 - f * 0.03
            lying = P[:, BI["pelvis"], 2] - GROUND0 < 0.4
            tgt[:, 2] = np.where(lying, GROUND0 + 0.075, tgt[:, 2])
        elif where == "chest":
            tgt = P[:, BI["spine_02"]] + f * 0.15 - lat * sg * 0.05 + u * 0.02
        elif where == "head":
            tgt = P[:, BI["head"]] + f * 0.14 + u * 0.10 + lat * sg * 0.04
        elif where == "mouth":
            hd = BI["head"]
            m = P[:, hd] + np.einsum("tij,j->ti", D[:, hd], MOUTH_OFF)
            hf = np.einsum("tij,j->ti", D[:, hd], TGT_FWD)
            tgt = m + hf * 0.02 + lat * sg * 0.07 - u * 0.09
        elif where == "thigh":
            th, ca = P[:, BI["thigh_" + s]], P[:, BI["calf_" + s]]
            tgt = th + 0.45 * (ca - th) + f * 0.10 + lat * sg * 0.07
        elif isinstance(where, (list, tuple)):
            # crit round 3: [out, fwd, height above the floor] from the pelvis in the heading frame
            # (a kneeling man's hands on the chest of the man on the ground before him)
            fh = nrm(f * np.array([1, 1, 0]))
            lh = nrm(lat * np.array([1, 1, 0]))
            tgt = P[:, BI["pelvis"]] * np.array([1, 1, 0]) + fh * where[1] + lh * sg * where[0]
            tgt[:, 2] = GROUND0 + where[2]
            tgt = seq_smooth(tgt, spec.get("smooth", 0.0), bool(C.get("loop")))
        else:
            continue
        C["D"] = solve_arm(D, C["pel"], C["root"], s, tgt, w)
        if spec.get("shape"):
            apply_hand(C, s, spec["shape"], w)
    return C


def sway_scale(C, k):
    """Scale an idle's horizontal pelvis travel about its mean (the feet stay planted: the foot lock
    re-solves the legs). For a capture whose weight shifts are theatrical."""
    pel = C["pel"]
    F = pel.shape[0]
    P = fk(C["D"], pel, C["root"], np.zeros(F))
    ank = {s: P[:, BI["foot_" + s]].copy() for s in ("l", "r")}
    m = pel[:, :2].mean(0)
    C["pel"] = pel.copy()
    C["pel"][:, :2] = m + k * (pel[:, :2] - m)
    C["D"] = solve_legs(C["D"], C["pel"], C["root"], ank)      # the feet stay where they stood
    return C


def calm_idle(C, spec):
    """Crit round 3 (item 1): a standing loop that reads as a man waiting, not an exercise. Built on a
    quiet stand-still stretch of a capture (its micro-motion kept):
      - the capture's own side and fore-aft sway capped (sway_cap / fwd_cap, half-amplitudes, m);
      - authored weight shifts at irregular times (`shifts` [[t_s, state], ...] or `n_shifts` auto):
        state +1 = weight on the left foot. The pelvis slides over the loaded foot (amp), the free hip
        drops (roll_deg, the free knee softens through the leg IK), the pelvis turns a little toward the
        free side, the shoulders tilt the other way (contrapposto) and the head stays level;
      - optional glances (`glances` [[t_s, yaw_deg, hold_s], ...]): head/neck turn and come back;
      - head roll soft-clamped to head_roll_max deg (world), the neck taking a share.
    Periodic over the loop (frame N == frame 0); the feet stay where they stood (leg IK, then the lock)."""
    D, pel = C["D"].copy(), C["pel"].copy()
    F = D.shape[0]
    N = F - 1
    ts = np.arange(F) / FPS
    T_ = N / FPS
    P = fk(D, pel, C["root"], np.zeros(F))
    ank = {s: np.repeat(P[:, BI["foot_" + s]].mean(0)[None], F, 0) for s in ("l", "r")}
    yaw = float(np.mean(heading(D)))
    lat = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    fwd = np.array([math.sin(yaw), -math.cos(yaw), 0.0])
    # 1. the capture's own sway capped
    m = pel.mean(0)
    for ax, cap in ((lat, spec.get("sway_cap", 0.010)), (fwd, spec.get("fwd_cap", 0.012))):
        x = (pel - m) @ ax
        half = max(float(np.ptp(x)) / 2, 1e-6)
        k = min(1.0, cap / half)
        pel -= (1 - k) * (x - x.mean())[:, None] * ax[None]
    # 1b. the trunk's own side lean (head over pelvis) capped too: head_cap half-amplitude, m
    hcap = spec.get("head_cap", 0.012)
    P1 = fk(D, pel, C["root"], np.zeros(F))
    h = (P1[:, BI["head"]] - P1[:, BI["pelvis"]]) @ lat
    hh = h - h.mean()
    half = max(float(np.ptp(hh)) / 2, 1e-6)
    if half > hcap:
        Lt = float(np.linalg.norm(H("head") - H("spine_01")))
        test = rotate_subtree(D[:1].copy(), BI["spine_01"], axis_angle(fwd[None], np.array([0.01])))
        dh = ((fk(test, pel[:1], C["root"][:1], np.zeros(1))[0, BI["head"]] - P1[0, BI["head"]]) @ lat) / 0.01
        ang = -(1 - hcap / half) * hh / (dh if abs(dh) > 1e-3 else Lt)
        D = rotate_subtree(D, BI["spine_01"], axis_angle(np.broadcast_to(fwd, (F, 3)), ang))
    # 2. authored weight shifts
    rng = np.random.default_rng(spec.get("seed", 1))
    shifts = spec.get("shifts")
    if shifts is None:
        n = int(spec.get("n_shifts", max(2, 2 * int(round(T_ / 10.0)))))
        n += n % 2
    if shifts is None and n == 0:
        shifts, start_state = [], 0.0
    elif shifts is None:
        gaps = rng.uniform(0.8, 1.25, n)
        gaps = gaps / gaps.sum() * T_
        dur0 = spec.get("shift_s", 1.3)
        t0 = rng.uniform(0.5, 1.2)
        times = t0 + np.concatenate([[0], np.cumsum(gaps)[:-1]])
        times = np.minimum(times, T_ - dur0 - 0.2)
        s0 = 1.0 if rng.uniform() < 0.5 else -1.0
        shifts = [[float(t), (-s0 if i % 2 == 0 else s0)] for i, t in enumerate(times)]
        start_state = s0
    else:
        start_state = spec.get("start", -shifts[0][1])
    dur = spec.get("shift_s", 1.3)
    state = np.full(F, float(start_state))
    prev = float(start_state)
    for t, sv in sorted(shifts):
        u = smoothstep(np.clip((ts - t) / dur, 0, 1))
        state = np.where(ts >= t, prev + (sv - prev) * u, state)
        prev = sv
    if abs(prev - start_state) > 1e-6:      # periodic: the loop ends in the state it starts in
        raise ValueError("calm_idle: shifts must return to the start state")
    amp = spec.get("amp", 0.017)
    pel = pel + (amp * state)[:, None] * lat[None]
    roll = np.radians(spec.get("roll_deg", 2.2)) * state
    yawp = np.radians(spec.get("yaw_deg", 2.0)) * state
    Rp = axis_angle(np.broadcast_to(fwd, (F, 3)), roll) @ rotz(yawp)
    D[:, BI["pelvis"]] = Rp @ D[:, BI["pelvis"]]
    # the shoulders tilt the other way; the head is levelled below
    D = rotate_subtree(D, BI["spine_02"], axis_angle(np.broadcast_to(fwd, (F, 3)), -spec.get("shoulder_k", 0.5) * roll))
    D = rotate_subtree(D, BI["spine_02"], rotz(-0.6 * yawp))
    # 3. glances
    # [t, yaw_deg (+ = to the figure's left), hold_s, pitch_deg (+ = up)]; glance_chest: the chest's
    # share (an alerted man turns head AND chest; a bored one only the head)
    chs = spec.get("glance_chest", 0.0)
    for g in spec.get("glances", []):
        t, deg = g[0], g[1]
        hold = g[2] if len(g) > 2 else 1.2
        pit = g[3] if len(g) > 3 else 0.0
        tin = spec.get("glance_in_s", 0.45)
        w = envelope(ts, [[t, 0.0], [t + tin, 1.0], [t + tin + hold, 1.0], [t + tin + hold + 0.7, 0.0]])
        a = np.radians(deg) * w
        if chs:
            D = rotate_subtree(D, BI["spine_02"], rotz(chs * a))
        D = rotate_subtree(D, BI["neck_01"], rotz(0.35 * (1 - chs) * a))
        D = rotate_subtree(D, BI["head"], rotz(0.65 * (1 - chs) * a))
        if pit:
            pa = -np.radians(pit) * w
            for b, f in (("spine_03", chs * 0.5), ("neck_01", 0.35), ("head", 0.65)):
                if f:
                    lat_b = np.einsum("tij,j->ti", D[:, BI["head"]], np.array([1.0, 0, 0]))
                    D = rotate_subtree(D, BI[b], axis_angle(lat_b, f * pa))
    # 4. head roll soft clamp (world)
    D = clamp_head_roll(D, spec.get("head_roll_max", 3.5))
    D = solve_legs(D, pel, C["root"], ank)
    C["D"], C["pel"] = D, pel
    C["calm"] = {"shifts": [[round(t, 2), s] for t, s in shifts], "amp_m": amp}
    return C


def clamp_head_roll(D, max_deg, passes=3):
    """Soft-clamp the head's world roll (ear to shoulder) to max_deg, the neck taking 30%: a standing
    man holds his head level; a tilted head reads as drunk or dazed (crit round 3)."""
    mx = math.radians(max_deg)
    for _ in range(passes):
        hl = np.einsum("tij,j->ti", D[:, BI["head"]], np.array([1.0, 0, 0]))
        hf = np.einsum("tij,j->ti", D[:, BI["head"]], TGT_FWD)
        r = np.arcsin(np.clip(hl[:, 2], -1, 1))
        want = 0.92 * mx * np.tanh(r / (0.92 * mx))
        sgn = np.sign(np.cross(hf, hl)[:, 2] + 1e-9)
        c = (want - r) * sgn
        D = rotate_subtree(D, BI["neck_01"], axis_angle(hf, 0.3 * c))
        D = rotate_subtree(D, BI["head"], axis_angle(hf, 0.7 * c))
    return D


def clamp_head_pitch(D, lo_deg, hi_deg, passes=2):
    """Soft-limit the head's pitch (forward of vertical, heading frame) to [lo, hi]: the 'look around'
    captures throw the head back at the ceiling, which reads as gazing at the sky (crit round 3)."""
    up_head = nrm(T("head") - H("head"))
    lo, hi = math.radians(lo_deg), math.radians(hi_deg)
    for _ in range(passes):
        yaw = heading(D)
        fwd = np.stack([np.sin(yaw), -np.cos(yaw), 0 * yaw], 1)
        u = np.einsum("tij,j->ti", D[:, BI["head"]], up_head)
        p = np.arctan2((u * fwd).sum(1), u[:, 2])
        s_ = 0.12
        want = np.where(p < lo + s_, lo + s_ * np.exp((p - lo - s_) / s_), p)       # smooth floor
        want = np.where(p > hi - s_, hi - s_ * np.exp(-(p - hi + s_) / s_), want)   # smooth ceiling
        c = want - p
        lat = np.einsum("tij,j->ti", D[:, BI["spine_03"]], np.array([1.0, 0, 0]))
        D = rotate_subtree(D, BI["neck_01"], axis_angle(lat, 0.3 * c))
        D = rotate_subtree(D, BI["head"], axis_angle(lat, 0.7 * c))
    return D


def stride_warp(C, k):
    """Crit round 3 (items 2, 4): shorten (k < 1) a locomotion loop's stride. The root line and the
    feet's fore-aft offsets from the pelvis scale by k (UE stride warping, done offline); the pelvis
    rises where the shorter reach lets the stance leg keep its extension; the legs are re-solved and
    the foot lock pins the result. With a retime, cadence and step can be set independently."""
    D, pel, root = C["D"], C["pel"].copy(), C["root"].copy()
    F = D.shape[0]
    P = fk(D, pel, root, np.zeros(F))
    disp = root[-1] - root[0]
    fwd = nrm(disp * np.array([1, 1, 0])) if np.linalg.norm(disp[:2]) > 1e-3 else TGT_FWD
    rel = pel - root
    root_n = root[0] + (root - root[0]) * k
    pel_n = root_n + rel
    ank = {}
    rise = []
    for s in ("l", "r"):
        a = P[:, BI["foot_" + s]]
        d = a - pel
        dfw = (d @ fwd)[:, None] * fwd[None]
        an = pel_n + d - (1 - k) * dfw
        hip = P[:, BI["thigh_" + s]]
        L0 = np.linalg.norm(a - hip, axis=1)
        hip_n = hip + (pel_n - pel)
        hd_n = np.linalg.norm((an - hip_n)[:, :2], axis=1)
        vz_old = hip[:, 2] - a[:, 2]
        vz_new = np.sqrt(np.clip(L0 ** 2 - hd_n ** 2, 0, None))
        rise.append(np.clip(vz_new - vz_old, 0, 0.06))
        ank[s] = an
    r = np.minimum(rise[0], rise[1]) * 0.8
    r = seq_smooth(r, 0.06, True)
    pel_n[:, 2] += r
    for s in ank:
        ank[s] = ank[s].copy()
    C["D"] = solve_legs(D, pel_n, root_n, ank)
    C["pel"], C["root"] = pel_n, root_n
    C["stride_warp"] = k
    return C


def arm_carriage(C, spec):
    """Crit round 3 (items 2, 11): a working man's run carries the arms lower and looser than a sports
    jog: the elbow flexion scaled by elbow_k (about the clip's own swing, so the swing stays), the
    upper arms lowered by lower_deg about the shoulder's lateral axis; the wrist straightened by
    wrist_k."""
    L = to_local(C["D"])
    F = L.shape[0]
    I = np.broadcast_to(np.eye(3), (F, 3, 3))
    for s in spec.get("sides", "lr"):
        lb, ub, hb = BI["lowerarm_" + s], BI["upperarm_" + s], BI["hand_" + s]
        L[:, lb] = lslerp(I, L[:, lb], spec.get("elbow_k", 1.0))
        if spec.get("wrist_k") is not None:
            L[:, hb] = lslerp(I, L[:, hb], spec["wrist_k"])
    D = from_local(L)
    if spec.get("lower_deg"):
        P = fk(D, C["pel"], C["root"], np.zeros(F))
        for s in spec.get("sides", "lr"):
            ub = BI["upperarm_" + s]
            u = P[:, BI["lowerarm_" + s]] - P[:, ub]
            # rotate the arm down toward the hanging direction, in the plane of the arm and the vertical
            ax = nrm(np.cross(u, np.array([0, 0, -1.0])) + 1e-9)
            D = rotate_subtree(D, ub, axis_angle(ax, np.full(F, np.radians(spec["lower_deg"]))))
    C["D"] = D
    return C


def feet_max(C, windows):
    """Keep the soles within h of the floor during [t0, t1] (a knock-down: the legs buckle, the feet
    are not swept to hip height)."""
    D, pel, root = C["D"], C["pel"], C["root"]
    F = D.shape[0]
    P = fk(D, pel, root, np.zeros(F))
    ts = np.arange(F) / FPS
    ank = {}
    for s in ("l", "r"):
        a = P[:, BI["foot_" + s]].copy()
        heel, ball, toe = contact_points(D, P, s)
        sole = np.minimum.reduce([heel[:, 2], ball[:, 2], toe[:, 2]]) - GROUND0
        cut = np.zeros(F)
        for t0, t1, h in windows:
            wv = envelope(ts, [[t0 - 0.12, 0], [t0, 1], [t1, 1], [t1 + 0.15, 0]])
            cut = np.maximum(cut, wv * np.clip(sole - h, 0, None))
        a[:, 2] -= cut
        ank[s] = a
    C["D"] = solve_legs(D, pel, root, ank)
    return C


def buckle(C, spec):
    """A knock-down's legs fold: from t0 the pelvis falls (gravity-like, t^2) to just above its lying
    height by t_sit - buttocks first, the back follows with the capture's own trunk timing."""
    pel = C["pel"].copy()
    F = pel.shape[0]
    ts = np.arange(F) / FPS
    t0, t1 = spec["t0"], spec["t_sit"]
    z0 = float(np.interp(t0, ts, pel[:, 2]))
    zs = float(pel[-1, 2]) + spec.get("above", 0.05)
    x = np.clip((ts - t0) / (t1 - t0), 0, 1)
    cur = np.where(ts >= t0, z0 - (z0 - zs) * x ** spec.get("power", 1.6), np.inf)
    pel[:, 2] = np.minimum(pel[:, 2], cur)
    pel[:, 2] = gauss_smooth(pel[:, 2], 1.0)
    C["pel"] = pel
    return C


def sit_beat(C, spec):
    """Crit round 3 (item 6): a knock-down sits before it lies. Between t0 and t_back the trunk is held
    near upright (k of the capture's backward tilt taken out) while buckle drops the pelvis behind the
    heels - the knees fold and the buttocks land first - then the back goes down to the capture's
    lying pose by t_back + fall_s. The legs keep their ankle targets."""
    D, pel, root = C["D"], C["pel"], C["root"]
    F = D.shape[0]
    ts = np.arange(F) / FPS
    P = fk(D, pel, root, np.zeros(F))
    ank = {s: P[:, BI["foot_" + s]].copy() for s in ("l", "r")}
    t0, tb = spec["t0"], spec["t_back"]
    w = envelope(ts, [[t0, 0.0], [t0 + spec.get("in_s", 0.15), 1.0], [tb, 1.0], [tb + spec.get("fall_s", 0.28), 0.0]])
    yaw = gauss_smooth(heading(D), 3.0)
    lat = np.stack([np.cos(yaw), np.sin(yaw), 0 * yaw], 1)
    fw = np.stack([np.sin(yaw), -np.cos(yaw), 0 * yaw], 1)
    v = P[:, BI["neck_01"]] - P[:, BI["pelvis"]]
    tilt = np.arctan2(-(v * fw).sum(1), v[:, 2])           # + = leaning back
    keep = math.radians(spec.get("keep_deg", 12))
    corr = np.clip(tilt - keep, 0, None) * spec.get("k", 0.85) * w
    # forward about the figure's left axis (+ tips forward, as in level_gaze)
    R = axis_angle(lat, corr)
    D = D.copy()
    D[:, BI["pelvis"]] = R @ D[:, BI["pelvis"]]
    D = rotate_subtree(D, BI["spine_01"], R)
    C["D"] = solve_legs(D, pel, root, ank)
    C["sit_beat"] = {"max_corr_deg": round(float(np.degrees(corr.max())), 1)}
    return C


def brace(C, spec):
    """A braced stance on an in-place loop: the feet moved to fixed spots (heading frame [left, fwd]
    from their mean), the pelvis lowered and rocked back with a pull rhythm, the trunk leaning back."""
    F = C["D"].shape[0]
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    org, R, _ = body_frames(C, "heading", 2.0)
    ank = {}
    for s in ("l", "r"):
        m = P[:, BI["foot_" + s]].mean(0)
        off = np.einsum("tij,j->ti", R, np.array([spec[s][0], spec[s][1], 0.0]))
        ank[s] = m[None] + off
        ank[s][:, 2] = m[2]
    T_ = (F - 1) / FPS
    per = T_ / max(1, round(T_ / spec.get("period", 1.7)))
    ts = np.arange(F) / FPS
    pulse = 0.5 - 0.5 * np.cos(2 * math.pi * 2 * ts / per)
    fw = R[:, :, 1]
    C["pel"] = C["pel"] - fw * (spec.get("back", 0.06) + spec.get("rock", 0.035) * pulse)[:, None]
    C["pel"][:, 2] -= spec.get("drop", 0.06)
    lat = R[:, :, 0]
    C["D"] = rotate_subtree(C["D"], BI["spine_01"], axis_angle(lat, -np.radians(spec.get("lean", 8) + spec.get("pulse_lean", 4) * pulse)))
    if spec.get("head_level", True) and spec.get("lean", 8):
        # the head comes back toward level (a man leaning back on a rope looks along it, not at the sky)
        C["D"] = rotate_subtree(C["D"], BI["neck_01"], axis_angle(lat, np.radians(0.7 * spec.get("lean", 8)) * np.ones(F)))
    C["D"] = solve_legs(C["D"], C["pel"], C["root"], ank)
    return C


def heel_kick(C, spec):
    """Less heel kick in the swing (a run in a floor-length kirtle): the knee bend above knee_max is
    reduced by share k while that foot is off the ground; the foot is kept clear of the floor."""
    D, pel, root = C["D"].copy(), C["pel"], C["root"]
    F = D.shape[0]
    P = fk(D, pel, root, np.zeros(F))
    kmax, k = math.radians(spec.get("knee_max_deg", 75)), spec.get("k", 0.5)
    for s in ("l", "r"):
        tb, cb = BI["thigh_" + s], BI["calf_" + s]
        th = P[:, cb] - P[:, tb]
        ca = P[:, BI["foot_" + s]] - P[:, cb]
        bend = np.arccos(np.clip((nrm(th) * nrm(ca)).sum(1), -1, 1))
        swing = ~C["contacts"][s]["any"].astype(bool)
        sw = gauss_smooth(swing.astype(float), 1.5)
        d = np.clip(bend - kmax, 0, None) * k * sw
        hinge = nrm(np.cross(th, ca))
        D = rotate_subtree(D, cb, axis_angle(hinge, -d))
        P2 = fk(D, pel, root, np.zeros(F))
        heel, ball, toe = contact_points(D, P2, s)
        low = np.minimum.reduce([heel[:, 2], ball[:, 2], toe[:, 2]]) - GROUND0
        bad = swing & (low < 0.03)
        if bad.any():                       # give back what would scrape the floor
            back = np.where(bad, d, 0)
            D = rotate_subtree(D, cb, axis_angle(hinge, back))
    C["D"] = D
    return C


def impact_frame(C):
    z = C["pel"][:, 2]
    vz = np.gradient(gauss_smooth(z, 1.0)) * FPS
    zmin = z.min()
    fell = np.where(vz < -0.8)[0]
    if not len(fell):
        return None
    for i in range(fell[0], len(z)):
        if z[i] < zmin + 0.03:
            return i
    return None


def bounce_whip(C, spec):
    """At the impact of a fall: the body bounces 3-5 cm and settles, the head whips (back, then
    forward), the arms flop."""
    i = impact_frame(C) if spec.get("at", "auto") == "auto" else int(spec["at"] * FPS)
    if i is None:
        return C
    F = C["D"].shape[0]
    tau = np.clip((np.arange(F) - i) / FPS, 0, None)
    on = (np.arange(F) >= i).astype(float)
    amp = spec.get("amp", 0.04)
    C["pel"] = C["pel"].copy()
    C["pel"][:, 2] += on * amp * np.abs(np.sin(2 * math.pi * spec.get("freq", 2.6) * tau)) * np.exp(-tau / spec.get("decay", 0.16))
    lat = np.einsum("tij,j->ti", C["D"][:, BI["spine_03"]], np.array([1.0, 0, 0]))
    wh = on * math.radians(spec.get("whip_deg", 22)) * np.exp(-tau / 0.14) * np.abs(np.sin(2 * math.pi * 2.8 * tau))
    D = C["D"]
    D = rotate_subtree(D, BI["neck_01"], axis_angle(lat, 0.4 * wh))
    D = rotate_subtree(D, BI["head"], axis_angle(lat, 0.6 * wh))
    fl = on * math.radians(spec.get("flop_deg", 12)) * np.exp(-tau / 0.12) * np.sin(2 * math.pi * 3.2 * tau)
    for s in ("l", "r"):
        D = rotate_subtree(D, BI["upperarm_" + s], axis_angle(lat, fl))
    C["D"] = D
    C["impact_frame"] = int(i)
    return C


def finger_life(C, amp=0.12, seed=0):
    """Fingers never freeze: a slow curl breath (period 3-5 s, seamless on loops) on each hand."""
    F = C["D"].shape[0]
    T_ = (F - 1) / FPS
    L = to_local(C["D"])
    rng = np.random.default_rng(seed)
    for s in ("l", "r"):
        per = rng.uniform(3.0, 5.0)
        k = max(1, int(round(T_ / per))) if C.get("loop") else T_ / per
        ph = rng.uniform(0, 2 * math.pi)
        sc = 1 + amp * np.sin(2 * math.pi * k * np.arange(F) / max(F - 1, 1) + ph)
        for n in FINGERS[s]:
            q = m2q(L[:, BI[n]])
            I = np.zeros_like(q)
            I[:, 0] = 1
            L[:, BI[n]] = q2m(qslerp(I, q, sc))
    C["D"] = from_local(L)
    return C


# ---------------------------------------------------------------------------------- chains
def chain_motion(clip, cache):
    """A one-shot spliced from several trims (stagger steps into a fall, a turn into a start): each
    segment is turned and moved so it starts where the previous one is `xfade` s before its end, and
    the overlap is cross-faded (parent-relative rotations, pelvis)."""
    segs = []
    for sg in clip["chain"]:
        M = source_motion({"src": sg["src"], "grip": clip.get("grip", "relaxed")}, cache)
        if sg.get("gaze") is not None:
            M = level_gaze(M, sg["gaze"])
        O = make_oneshot(M, sg["trim"][0], sg["trim"][1], "feet", sg.get("hold"), sg.get("warp"),
                         sg.get("reverse", False))
        segs.append((O, sg.get("xfade", 0.25), sg.get("turn", 0.0)))
    out = segs[0][0]
    for O, xf, turn in segs[1:]:
        K = max(2, int(round(xf * FPS)))
        Fa = out["D"].shape[0]
        i = Fa - K
        ya = gauss_smooth(heading(out["D"]), 2.0)[i]
        yo = heading(O["D"][:1])[0]
        O2 = rotate_about_z(O, ya - yo + math.radians(turn), (0.0, 0.0))
        O2["pel"] = O2["pel"].copy()
        O2["pel"][:, :2] += out["pel"][i, :2] - O2["pel"][0, :2]
        La, Lo = to_local(out["D"][i:]), to_local(O2["D"][:K])
        u = smoothstep((np.arange(K) + 1) / (K + 1))
        Lb = lslerp(La, Lo, u[:, None])
        Db = from_local(Lb)
        pb = out["pel"][i:] * (1 - u)[:, None] + O2["pel"][:K] * u[:, None]
        new = dict(out)
        new["D"] = np.concatenate([out["D"][:i], Db, O2["D"][K:]])
        new["pel"] = np.concatenate([out["pel"][:i], pb, O2["pel"][K:]])
        new["root"] = np.zeros((new["D"].shape[0], 3))
        new["seconds"] = (new["D"].shape[0] - 1) / FPS
        out = new
    out["src_window"] = [clip["chain"][0]["trim"][0], clip["chain"][-1]["trim"][1]]
    out["chain"] = [{"src": sg["src"], "trim": sg["trim"]} for sg in clip["chain"]]
    return out


def end_into(C, T, seconds, expect_deg=0.0):
    """Blend the last `seconds` into frame 0 of clip T (pose relative to its root), placed where the
    pelvis ends; C['end_root'] is set so the root bake ends exactly at T's root."""
    D, pel = C["D"], C["pel"]
    F = D.shape[0]
    TD, Tp = rel_D(T, 0)
    hC = gauss_smooth(heading(D), 1.0)
    hT = float(heading(TD[None])[0])
    y = float(hC[-1]) - hT
    y0 = float(C["start_root"][1]) if C.get("start_root") else float(hC[0])
    e = math.radians(expect_deg)       # the clip's intended turn picks the branch (a +90 is not a -270)
    y = y0 + e + ((y - y0 - e + math.pi) % (2 * math.pi)) - math.pi
    Rz = rotz(np.array(y))
    Dt = np.einsum("ij,bjk->bik", Rz, TD)
    pt = Rz @ Tp
    off = pel[-1, :2] - pt[:2]
    pt[:2] += off
    K = max(2, min(F - 1, int(round(seconds * FPS))))
    u = smoothstep((np.arange(K) + 1) / K)
    L = to_local(D[F - K:])
    Lt = to_local(Dt[None])[0]
    D = D.copy()
    D[F - K:] = from_local(lslerp(L, np.broadcast_to(Lt, L.shape), u[:, None]))
    pel = pel.copy()
    pel[F - K:] = pel[F - K:] * (1 - u)[:, None] + pt[None] * u[:, None]
    C["D"], C["pel"] = D, pel
    C["end_root"] = (np.array([off[0], off[1], 0.0]), y)
    C["end_into"] = {"into": T.get("name"), "seconds": K / FPS}
    return C


# ---------------------------------------------------------------------------------- aim offset
def aim_grid(clip, done):
    """Point aim-offset poses (crit round 2): the held point of `aim_from` re-aimed over a yaw x pitch
    grid - the spine takes a share of the yaw and leans back for a high point, the pointing arm is
    IK'd straight along the aim with the palm down, the head looks along it. One frame per pose."""
    S = done[clip["aim_from"]]
    F = S["D"].shape[0]
    k = min(F - 1, int(round(clip.get("at", 0.9) * FPS)))
    side = clip.get("side") or S.get("point_side", "r")
    D0, p0 = rel_D(S, k)
    h0 = float(heading(D0[None])[0])
    R0 = rotz(np.array(-h0))
    D0 = np.einsum("ij,bjk->bik", R0, D0)
    p0 = R0 @ p0
    Pz = fk(D0[None], p0[None], np.zeros((1, 3)), np.zeros(1))[0]
    fm = (Pz[BI["foot_l"]] + Pz[BI["foot_r"]]) / 2
    p0 = p0 - np.array([fm[0], fm[1], 0.0])
    poses, grid = [], []
    for pitch in clip["pitch"]:
        for yaw in clip["yaw"]:
            D = D0[None].copy()
            pel = p0[None].copy()
            lat = np.array([1.0, 0, 0])
            for b in ("spine_01", "spine_02", "spine_03"):
                D = rotate_subtree(D, BI[b], rotz(np.array([math.radians(yaw) * 0.12])))
            for b in ("spine_02", "spine_03"):
                latw = np.einsum("tij,j->ti", D[:, BI[b]], lat)
                D = rotate_subtree(D, BI[b], axis_angle(latw, np.array([-math.radians(max(pitch, 0)) * 0.07])))
            y, p = math.radians(yaw), math.radians(pitch)
            d = np.array([math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)])
            P = fk(D, pel, np.zeros((1, 3)), np.zeros(1))
            sh = P[0, BI["upperarm_" + side]]
            wrist = sh + d * (L_UA[side] + L_LA[side]) * 0.97
            dn = np.array([0, 0, -1.0]) - (np.array([0, 0, -1.0]) @ d) * d
            if np.linalg.norm(dn) < 0.2:
                dn = np.array([0, 1.0, 0])
            Gd = frame(d, dn)
            Rh = (Gd @ PALM[side]["G"].T)[None]
            D = solve_arm(D, pel, np.zeros((1, 3)), side, wrist[None], np.ones(1), Rh)
            for b, f in (("neck_01", 0.35), ("head", 0.6)):
                hf = np.einsum("tij,j->ti", D[:, BI["head"]], TGT_FWD)
                R = rot_between(hf, d[None])
                q = m2q(R)
                I = np.zeros_like(q)
                I[:, 0] = 1
                D = rotate_subtree(D, BI[b], q2m(qslerp(I, q, np.full(1, f))))
            Ct = {"D": D, "pel": pel, "root": np.zeros((1, 3))}
            Ct = arm_targets(Ct, {other(side): "mouth"})
            D = Ct["D"]
            poses.append((D[0], pel[0]))
            grid.append({"frame": len(poses) - 1, "yaw_deg": yaw, "pitch_deg": pitch})
    G = len(poses)
    C = {"D": np.stack([q[0] for q in poses]), "pel": np.stack([q[1] for q in poses]), "fps": FPS,
         "root": np.zeros((G, 3)), "root_yaw": np.zeros(G), "loop": False, "src_window": S["src_window"],
         "seconds": (G - 1) / FPS, "stats": S["stats"],
         "lock": {"ground_shift_m": 0.0, "pelvis_drop_max_m": 0.0}}
    apply_hand(C, side, "point", np.ones(G))
    apply_hand(C, other(side), "cup", np.ones(G))
    P = fk(C["D"], C["pel"], C["root"], np.zeros(G))
    C["contacts"] = detect_contacts(C["D"], P, FPS)
    C["aim_grid"] = {"side": side, "poses": grid, "yaw_deg": clip["yaw"], "pitch_deg": clip["pitch"],
                     "from": clip["aim_from"], "at_s": k / FPS}
    return C


# ---------------------------------------------------------------------------------- props: preview
PROP_COL = {"wood": (0.33, 0.22, 0.12), "net": (0.78, 0.56, 0.20), "horn": (0.86, 0.80, 0.64),
            "rope": (0.62, 0.52, 0.34), "basket": (0.52, 0.40, 0.22)}


def _prim_cyl(name, parent, p0, p1, r, col, r2=None):
    from mathutils import Vector
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    if r2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r, depth=d.length, location=(0, 0, 0))
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=r, radius2=r2, depth=d.length, location=(0, 0, 0))
    ob = bpy.context.active_object
    ob.name = name
    ob.data.materials.append(make_mat(name + "_m", col))
    ob.parent = parent
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    ob.location = (p0 + p1) / 2
    return ob


def _prim_ell(name, parent, c, sc, col):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=1.0, location=(0, 0, 0))
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = sc
    ob.location = c
    ob.data.materials.append(make_mat(name + "_m", col))
    ob.parent = parent
    return ob


def _curve(name, n, col, r=0.008):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    sp = cu.splines.new("POLY")
    sp.points.add(n - 1)
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(make_mat(name + "_m", col))
    bpy.context.scene.collection.objects.link(ob)
    return ob


def build_prop_preview(tr):
    """Blender stand-ins for the hunt kit props (IMPL_M2 4.x sizes), parented to an empty that is
    placed per frame from the prop track."""
    pid = tr["id"]
    em = bpy.data.objects.new("pv_prop_" + pid, None)
    bpy.context.scene.collection.objects.link(em)
    em.rotation_mode = "QUATERNION"
    parts = {"empty": em}
    pf = "pv_prop_" + pid + "_"
    if pid == "fleyg_pole":
        _prim_cyl(pf + "shaft", em, (-0.75, 0, 0), (2.42, 0, 0), 0.021, PROP_COL["wood"])
        for k, sg in enumerate((1, -1)):
            a = math.radians(17)
            _prim_cyl(pf + f"prong{k}", em, (2.38, 0, 0), (2.38 + 0.42 * math.cos(a), 0, sg * 0.42 * math.sin(a)),
                      0.014, PROP_COL["wood"])
        _prim_ell(pf + "net", em, (2.25, 0, 0), (0.32, 0.075, 0.075), PROP_COL["net"])
    elif pid == "hand_net":
        _prim_ell(pf + "bundle", em, (0, 0, 0), (0.13, 0.11, 0.09), PROP_COL["net"])
        parts["cord"] = _curve(pf + "cord", 2, PROP_COL["rope"], 0.005)
    elif pid == "throw_net":
        _prim_ell(pf + "bundle", em, (0, 0, 0), (0.24, 0.17, 0.11), PROP_COL["net"])
    elif pid == "horn":
        _prim_cyl(pf + "horn", em, (-0.13, 0, 0), (0.30, 0, 0.03), 0.012, PROP_COL["horn"], r2=0.05)
    elif pid == "stick":
        _prim_cyl(pf + "stick", em, (-0.07, 0, 0), (tr.get("len_m", 1.0) + 0.01, 0, 0), 0.016, PROP_COL["wood"])
    elif pid == "creel":
        _prim_cyl(pf + "bail", em, (0, 0, 0.0), (0, 0, -0.17), 0.008, PROP_COL["wood"])
        _prim_cyl(pf + "basket", em, (0, 0, -0.17), (0, 0, -0.47), 0.16, PROP_COL["basket"])
    elif pid == "rope":
        parts["rope"] = _curve(pf + "line", 4, PROP_COL["rope"], 0.012)
    return parts


def pose_prop_preview(parts, tr, i):
    from mathutils import Matrix
    em = parts["empty"]
    em.matrix_world = Matrix(tr["W"][i].tolist())
    if "cord" in parts:
        cf = tr["extra"].get("cord_from")
        a = cf[i] if (cf is not None and tr["attached"][i]) else tr["W"][i, :3, 3]
        b = tr["W"][i, :3, 3]
        sp = parts["cord"].data.splines[0]
        sp.points[0].co = (*a, 1)
        sp.points[1].co = (*b, 1)
    if "rope" in parts:
        A = tr["extra"]["anchor"][i]
        fl, fr = tr["extra"]["fists"][0][i], tr["extra"]["fists"][1][i]
        near, far = (fl, fr) if np.linalg.norm(fl - A) < np.linalg.norm(fr - A) else (fr, fl)
        tail = far + nrm(far - A) * 0.7
        tail[2] = max(GROUND0 + 0.01, tail[2] - 0.35)
        sp = parts["rope"].data.splines[0]
        for k, p in enumerate((A, near, far, tail)):
            sp.points[k].co = (*p, 1)


def prop_json(tr, C):
    """The prop track in root space (UE: component space after the -90 deg mesh yaw), rounded."""
    F = C["D"].shape[0]
    ry = C.get("root_yaw", np.zeros(F))
    Rr = rotz(np.asarray(ry, float))
    Wl = tr["W"].copy()
    Wl[:, :3, :3] = np.einsum("tji,tjk->tik", Rr, tr["W"][:, :3, :3])
    Wl[:, :3, 3] = np.einsum("tji,tj->ti", Rr, tr["W"][:, :3, 3] - C["root"])
    q = qcont(m2q(Wl[:, :3, :3]))
    att = tr["attached"]
    out = {"id": tr["id"], "hand": tr["hand"], "socket": tr["socket"], "place": tr["place"],
           "grips_m_along_axis": tr["grips"],
           "rel_to_socket": tr["rel"].round(5).tolist() if tr.get("rel") is not None else None,
           "attached_frames": [[int(a), int(b - 1)] for a, b in spans(att)],
           "ik_weight": [round(float(x), 3) for x in tr["w"]],
           "track": {"space": "root (Blender axes, m; UE cm = (x, -y, z) * 100 before the mesh yaw)",
                     "pos": Wl[:, :3, 3].round(4).tolist(), "quat_wxyz": q.round(5).tolist()}}
    for k in ("release_frame", "release_speed_mps", "release_hand_speed_mps", "whirl", "len_m", "butt_m", "planted"):
        if k in tr:
            out[k] = tr[k]
    cf = tr["extra"].get("cord_from")
    if cf is not None:      # crit round 3: the whirl cord's hand end (root space), for previews and a UE cable
        out["cord_from"] = np.einsum("tji,tj->ti", Rr, cf - C["root"]).round(4).tolist()
    return out


# =============================================================================================
# main
# =============================================================================================
def source_motion(clip, cache, key="src"):
    src_path = os.path.join(DL, clip[key])
    grip = clip.get("grip", "relaxed")
    ck = (src_path, grip)
    if ck not in cache:
        cache[ck] = retarget_take(Source(src_path), grip)
    M = dict(cache[ck])
    M["D"] = M["D"].copy()
    M["stats"] = dict(M["stats"])
    return M


def reroot_inplace(C):
    """In-place loops: the mean of the feet sits on the (still) root at the origin, so standing clips
    share one stance convention with the one-shots' feet anchors."""
    F = C["D"].shape[0]
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    m = np.mean([feet_mid(P, i) for i in range(F)], axis=0)
    # move the figure (not just the Root bone) so the mean of the feet is the actor origin: with root
    # motion off UE keeps the Root bone's own translation, so the Root stays at the origin
    C["pel"] = C["pel"] - m * np.array([1, 1, 0])
    C["root"] = np.zeros((F, 3))
    C["root_yaw"] = np.zeros(F)
    return C


def roll_loop(C, k):
    """Start a loop k frames later (frame N == frame 0 kept, travel carried over the wrap)."""
    F = C["D"].shape[0]
    N = F - 1
    if k % N == 0:
        return C
    disp = (C["root"][N] - C["root"][0]) * np.array([1, 1, 0])
    i = np.arange(N) + k
    idx, wrap = i % N, (i >= N)[:, None]
    D = C["D"][idx]
    pel = C["pel"][idx] + wrap * disp
    root = C["root"][idx] + wrap * disp
    o = root[0] * np.array([1, 1, 0])
    pel, root = pel - o, root - o
    C["D"] = np.concatenate([D, D[:1]])
    C["pel"] = np.concatenate([pel, pel[:1] + disp])
    C["root"] = np.concatenate([root, root[:1] + disp])
    for s in C["contacts"]:
        for key, v in C["contacts"][s].items():
            if isinstance(v, np.ndarray) and len(v) == F:
                r = v[idx]
                C["contacts"][s][key] = np.concatenate([r, r[:1]])
    C["phase_roll"] = int(k)
    return C


def left_plant_frame(C):
    c = C["contacts"]["l"]["any"][:-1]
    n = len(c)
    for i in range(n):
        if c[i] and not c[i - 1]:
            return i
    return 0


def build_motion(clip, cache, done):
    """Everything up to and including the foot lock and root bake. Returns the final motion C."""
    name = clip["name"]
    if clip.get("mirror_of"):
        C = mirror_clip(done[clip["mirror_of"]])
        C["src_window"] = done[clip["mirror_of"]]["src_window"]
        C["stats"] = done[clip["mirror_of"]]["stats"]
        C["lock"] = done[clip["mirror_of"]]["lock"]
        C["mirror"] = True
        C.pop("props", None)
        return C
    if clip.get("aim_from"):
        C = aim_grid(clip, done)
        C["name"] = name
        C["source_clip"] = clip
        return C
    if clip.get("hold_from"):
        Sx = done[clip["hold_from"]]
        C = hold_pose(Sx, Sx["D"].shape[0] - 1, clip.get("seconds", 4.0))
        C["stats"] = Sx["stats"]
        M = None
    elif clip.get("chain"):
        C = chain_motion(clip, cache)
        C["stats"] = source_motion({"src": clip["chain"][0]["src"]}, cache)["stats"]
        M = None
    else:
        M = source_motion(clip, cache)
        if clip.get("gaze") is not None:
            M = level_gaze(M, clip["gaze"])
        fps = M["fps"]
        dur = (M["D"].shape[0] - 1) / fps
        if clip.get("loop"):
            a, b = clip.get("search", [0, dur])
            lmin, lmax = clip.get("length", [0.9, 2.6])
            C = make_loop(M, a, min(b, dur), lmin, lmax, clip.get("xfade", 0.35), clip.get("straighten", True))
            if clip.get("gaze") is not None and clip.get("calm") is not None:
                C["stats"] = M["stats"]
                C = level_gaze(C, clip["gaze"])      # crit round 3: level the loop's own window
        else:
            a, b = clip.get("trim", [0, dur])
            C = make_oneshot(M, a, min(b, dur), clip.get("anchor", "feet"), clip.get("hold"), clip.get("warp"),
                             clip.get("reverse", False))
        C["stats"] = M["stats"]
        if clip.get("mirror"):        # crit round 3: a left-handed capture played right-handed
            C["D"] = np.einsum("ij,tbjk,kl->tbil", SX, C["D"][:, MIRROR], SX)
            C["pel"] = C["pel"] * np.array([-1.0, 1, 1])
            C["root"] = C["root"] * np.array([-1.0, 1, 1])
    C["name"] = name
    if clip.get("speed_target") and C["loop"]:
        v = float(np.linalg.norm(C["root"][-1, :2] - C["root"][0, :2]) / C["seconds"])
        f = float(np.clip(clip["speed_target"] / max(v, 1e-3), 0.88, 1.12))
        if abs(f - 1) > 0.005:
            C = retime_loop(C, f)
            C["name"] = name
    if clip.get("retime") and C["loop"]:          # crit round 3: cadence set outright (with stride)
        C = retime_loop(C, clip["retime"])
        C["name"] = name
    if clip.get("stride") and C["loop"]:
        C = stride_warp(C, clip["stride"])
    if clip.get("sway_scale"):
        C = sway_scale(C, clip["sway_scale"])
    if clip.get("calm") is not None:
        C = calm_idle(C, dict({"seed": sum(map(ord, name))}, **clip["calm"]))
    if clip.get("brace"):
        C = brace(C, clip["brace"])
    if clip.get("upright"):
        u = clip["upright"]
        C = make_upright(C, u["blend"], u.get("raise", 0.0), u.get("head", 0.5))
    if clip.get("crouch"):
        C = make_crouch(C, clip["crouch"]["drop"], clip["crouch"]["lean"])
    if clip.get("gaze_final") is not None:     # crit round 3: re-level the gaze after straightening a stoop
        C = level_gaze(C, clip["gaze_final"])
    if clip.get("graft"):
        g = clip["graft"]
        Gm = source_motion({"src": g["src"]}, cache)
        C = graft_pose(C, Gm, g["at"], g["env"], g.get("bones"))
    if clip.get("arm_swing"):
        C = amplify_arm_swing(C, clip["arm_swing"])
    if clip.get("arm_carriage"):
        C = arm_carriage(C, clip["arm_carriage"])
    for h in clip.get("hands", []):
        F = C["D"].shape[0]
        w = envelope(np.arange(F) / FPS, h["env"]) if "env" in h else np.ones(F)
        side = h["side"]
        if side == "auto_point":
            # the arm reaching farthest from its shoulder at the hold points; the other cups
            k = int(round(h.get("at", 0) * FPS))
            P0 = fk(C["D"][k:k + 1], C["pel"][k:k + 1], np.zeros((1, 3)), np.zeros(1))[0]
            reach = {s: np.linalg.norm(P0[BI["hand_" + s]] - P0[BI["upperarm_" + s]]) for s in ("l", "r")}
            side = max(reach, key=reach.get)
            C["point_side"] = side
            if h.get("other"):
                apply_hand(C, "l" if side == "r" else "r", h["other"], w)
        apply_hand(C, side, h["shape"], w)
    if clip.get("breathe"):
        b = clip["breathe"]
        C = add_breathing(C, b.get("tile", 1), b["amp"], b.get("n", 1))
    if clip.get("twitch"):
        C = add_twitches(C, clip["twitch"])
    if clip.get("start_from"):
        C = blend_from(C, done[clip["start_from"]], clip.get("start_blend", 0.6))
    if clip.get("toes", True):
        C = clamp_toes(C, clip.get("toe_up_max", 35.0))
    if clip.get("settle_into"):
        C = settle_into(C, done[clip["settle_into"]], clip.get("settle_s", 1.0))
        Fs = C["D"].shape[0]
        Ps = fk(C["D"], C["pel"], np.zeros((Fs, 3)), np.zeros(Fs))
        C["settle_ank"] = {sd: Ps[:, BI["foot_" + sd]].copy() for sd in ("l", "r")}
    if clip.get("end_into"):
        C = end_into(C, done[clip["end_into"]], clip.get("end_s", 0.8), clip.get("end_turn", 0.0))
    if clip.get("ease_out"):             # finisher: come to rest instead of hitting the next hold as a wall
        C = ease_out(C, clip["ease_out"])
    if clip.get("contact"):
        C["contact_h"], C["contact_v"] = clip["contact"].get("h"), clip["contact"].get("v")
    if clip.get("pin_cap"):
        C["pin_cap"] = clip["pin_cap"]
    if clip.get("lock", True):
        C = lock_motion(C)
        if C.get("settle_ank") is not None:
            C = restore_settle(C)
    else:
        F = C["D"].shape[0]
        P0 = fk(C["D"], C["pel"], C["root"], np.zeros(F))
        g = ground_level(C["D"], P0)
        C["pel"][:, 2] -= g - GROUND0
        P0 = fk(C["D"], C["pel"], C["root"], np.zeros(F))
        C["contacts"] = detect_contacts(C["D"], P0, FPS)
        C["lock"] = {"ground_shift_m": float(g - GROUND0), "pelvis_drop_max_m": 0.0}
    if clip.get("buckle"):
        C = buckle(C, clip["buckle"])
    if clip.get("sit_beat"):
        C = sit_beat(C, clip["sit_beat"])
    if clip.get("feet_max"):
        C = feet_max(C, clip["feet_max"])
    if clip.get("heel_kick"):
        C = heel_kick(C, clip["heel_kick"])
    if clip.get("bounce"):
        C = bounce_whip(C, clip["bounce"])
    if clip.get("toes", True):           # again on the locked legs: the toe has the last word
        C = clamp_toes(C, clip.get("toe_up_max", 35.0), ground=GROUND0)
    if C["loop"]:
        moving = np.linalg.norm(C["root"][-1, :2] - C["root"][0, :2]) > 0.05
        if not moving:
            if not clip.get("hold_from"):        # a held pose keeps its parent clip's root
                C = reroot_inplace(C)
            else:
                C["root_yaw"] = np.zeros(C["D"].shape[0])
        else:
            C["root_yaw"] = np.zeros(C["D"].shape[0])
            if clip.get("phase", "left_plant") == "left_plant":
                C = roll_loop(C, left_plant_frame(C))      # every locomotion loop starts on the left plant
    else:
        C = bake_root(C, clip.get("root_start", "feet"), clip.get("root_end", "feet"))
    # crit round 2 layers, in the final space (after the lock and the root): hands and arms only
    if clip.get("finger_life", True):
        C = finger_life(C, seed=sum(map(ord, name)))
    if clip.get("palm_down"):
        pd = clip["palm_down"]
        F = C["D"].shape[0]
        side = C.get("point_side", "r") if pd.get("side", "auto") == "auto" else pd["side"]
        C = palm_down(C, side, envelope(np.arange(F) / FPS, pd["env"]) if "env" in pd else np.ones(F))
    for hp in clip.get("head_pitch", []):     # + tips the head forward (a drinking capture's head-back -> a horn blow)
        F = C["D"].shape[0]
        w = envelope(np.arange(F) / FPS, hp["env"]) if "env" in hp else np.ones(F)
        lat = np.einsum("tij,j->ti", C["D"][:, BI["spine_03"]], np.array([1.0, 0, 0]))
        for b, f in (("spine_03", hp.get("chest", 0.0)), ("neck_01", 0.45), ("head", 0.55)):
            if f:
                C["D"] = rotate_subtree(C["D"], BI[b], axis_angle(lat, np.radians(hp["deg"]) * f * w))
    for spec in clip.get("arms", []):
        C = arm_targets(C, spec)
    if clip.get("calm") is not None:     # the last word on the head: level (breathing, crouch, props move it)
        pr = clip["calm"].get("head_pitch_range", [-6, 24])
        if pr:
            C["D"] = clamp_head_pitch(C["D"], pr[0], pr[1])
        C["D"] = clamp_head_roll(C["D"], clip["calm"].get("head_roll_max", 3.5))
    if clip.get("smooth_feet"):          # finisher: a one-frame pop (the capture's, or the foot lock's release)
        sf = clip["smooth_feet"]
        C = smooth_feet(C, sf.get("sides", "lr"), sf.get("sigma", 2.0))
    if clip.get("ground"):               # finisher: on the ground on the real skinned bodies, every frame
        C = ground_contact(C, clip["ground"])
    C["props"] = place_props(C, clip)
    C["source_clip"] = clip
    return C


# ---------------------------------------------------------------------------------- ground contact
# (finisher round) The knock-down clips were grounded on the reference rig's joints, so the skinned
# bodies floated (get_up's roll: the whole man 7 cm up) or sank (the sit impact -15 cm, the sprawl
# -5 cm). These solve on the real skinned surface of the bodies that get knocked down, played the way
# UE plays a clip on them (rotations as they are, pelvis AnimationScaled, other bones the body's own
# rest translations: crit_render.py pose_body), from Data/People/ground_proxy.npz (ground_proxy.py).
_GP = None


def ground_proxy():
    global _GP
    if _GP is not None:
        return _GP
    _GP = {}
    p = os.path.join(PEOPLE, "ground_proxy.npz")
    if not os.path.exists(p):
        log("! no ground_proxy.npz (run Tools/People/ground_proxy.py): no skinned ground solve")
        return _GP
    z = np.load(p)
    for cid in z["bodies"]:
        cid = str(cid)
        V, W, J, R = z[cid + "__v"].astype(float), z[cid + "__w"].astype(float), z[cid + "__j"].astype(int), z[cid + "__rest"]
        Ri = np.linalg.inv(R)
        vloc = np.einsum("vkij,vj->vki", Ri[J][:, :, :3, :3], V) + Ri[J][:, :, :3, 3]
        tloc = np.zeros((NB, 3))
        for b in range(NB):
            if PAR[b] >= 0:
                tloc[b] = (Ri[PAR[b]] @ R[b])[:3, 3]
        feet = {sd: np.isin(J[:, 0], [BI["foot_" + sd], BI["ball_" + sd]]) for sd in ("l", "r")}
        _GP[cid] = {"vloc": vloc, "W": W, "J": J, "tloc": tloc, "k": float(z[cid + "__pelk"][0]), "feet": feet}
    return _GP


def body_min_z(C, cid, feet=False):
    """Per frame, the lowest point (m) of body cid's skinned surface playing motion C as UE would
    (feet=True: also the lowest point of each boot, vertices led by foot_/ball_<s>: (all, {s: ...}))."""
    G = ground_proxy()[cid]
    D, F = C["D"], C["D"].shape[0]
    ry = C.get("root_yaw", np.zeros(F))
    P = fk(D, C["pel"], C["root"], ry)
    Rw = np.einsum("tbij,bjk->tbik", D, RREST)
    Rw[:, BI["Root"]] = rotz(np.asarray(ry, float)) @ RREST[BI["Root"]]
    Pb = np.zeros((F, NB, 3))
    rb = BI["Root"]
    for b in range(NB):
        if b == rb:
            Pb[:, b] = P[:, b]
        elif BN[b] == "pelvis":
            Pb[:, b] = P[:, rb] + G["k"] * (P[:, b] - P[:, rb])
        else:
            Pb[:, b] = Pb[:, PAR[b]] + np.einsum("tij,j->ti", Rw[:, PAR[b]], G["tloc"][b])
    out = np.zeros(F)
    fo = {"l": np.zeros(F), "r": np.zeros(F)}
    J, W, vl = G["J"], G["W"], G["vloc"]
    for t in range(F):
        R2 = Rw[t, :, 2, :]
        z = (W * (np.einsum("vkj,vkj->vk", R2[J], vl) + Pb[t, J, 2])).sum(1)
        out[t] = z.min()
        if feet:
            for sd in fo:
                fo[sd][t] = z[G["feet"][sd]].min()
    return (out, fo) if feet else out


def ground_report(C):
    """(sink, float) in cm over the clip: the deepest any proxy body goes below the ground, and the
    highest the lowest body floats (a frame where every body is off the ground)."""
    gp = ground_proxy()
    if not gp:
        return None
    m = np.array([body_min_z(C, cid) for cid in gp])
    return {"sink_max_cm": round(float(-min(0.0, m.min())) * 100, 1),
            "float_max_cm": round(float(max(0.0, m.min(0).max())) * 100, 1),
            "spread_cm": round(float((m.max(0) - m.min(0)).max()) * 100, 1)}


def ground_contact(C, spec):
    """Keep the body on the ground every frame: the pelvis (the whole figure) is moved up or down so the
    median knocked-down body touches the ground and none sinks more than tol_cm; a foot that was on or
    near the ground stays planted (two-bone leg IK), so lifting a sunk seat bends the knees instead of
    floating the boots. spec: {"tol_cm": 1.2, "sigma": 1.5, "iters": 4, "feet_cm": 4, "frames": [a, b] (s)}."""
    gp = ground_proxy()
    if not gp:
        return C
    tol = spec.get("tol_cm", 1.2) / 100.0
    keep = spec.get("feet_cm", 4.0) / 100.0
    F = C["D"].shape[0]
    win = np.ones(F, bool)
    if spec.get("frames"):
        a, b = spec["frames"]
        ts = np.arange(F) / FPS
        win = (ts >= a) & (ts <= b)
    before = ground_report(C)
    ids = list(gp)
    ks = np.array([gp[cid]["k"] for cid in ids])[:, None]
    for it in range(spec.get("iters", 5)):
        res = [body_min_z(C, cid, feet=True) for cid in ids]
        allz = np.array([r[0] for r in res])
        need = -allz / ks                                   # clip-pelvis dz that grounds each body
        hard = need.max(0) - tol                            # nobody sinks more than tol
        dz = np.maximum(np.median(need, 0), hard)
        dz = np.maximum(gauss_smooth(dz, spec.get("sigma", 1.5)), hard)
        dz = gauss_smooth(dz, 0.8) * win
        D, pel, root = C["D"], C["pel"], C["root"]
        P = fk(D, pel, root, np.zeros(F))
        ank, fmove = {}, 0.0
        for sd in ("l", "r"):
            fz = np.array([r[1][sd] for r in res])          # each body's boot bottom (m)
            # A boot on or near the ground stays planted and is set ON it (the median boot touching,
            # none deeper than tol); one in the air rides with the body. The weight is eased in
            # time: a hard switch would make the ankle target jump (a pop).
            near = gauss_smooth(1.0 - smoothstep((np.median(fz, 0) - 0.015) / max(1e-3, keep - 0.015)), 2.0)
            touch = np.maximum(-np.median(fz / ks, 0), ((-tol - fz) / ks).max(0))
            touch = gauss_smooth(touch, 1.5)               # the lowest boot vertex switches frame to frame
            delta = (near * touch + (1.0 - near) * dz) * win
            fmove = max(fmove, float(np.abs(near * touch * win).max()))
            ank[sd] = P[:, BI["foot_" + sd]].copy()
            ank[sd][:, 2] += delta
        if np.abs(dz).max() < 0.002 and fmove < 0.002:
            break
        C["pel"] = pel.copy()
        C["pel"][:, 2] += dz
        C["D"] = solve_legs(D, C["pel"], root, ank)
    C["ground"] = {"before": before, "after": ground_report(C)}
    log(f"{C.get('name')}: ground contact {json.dumps(C['ground'])}")
    return C


def restore_settle(C):
    """(finisher) The foot lock can lift a settle's last step off the ground (its per-foot floor is the
    5th percentile of the whole clip, which for a get-up is a kneeling foot's): put both ankles back where
    settle_into planted them - on the next clip's frame-0 spots - over the settle, eased in over 0.25 s."""
    S = int(round(C["settle"]["seconds"] * FPS))
    F = C["D"].shape[0]
    a = F - S - 1
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    w = np.zeros(F)
    w[a:] = smoothstep((np.arange(F - a)) / (0.25 * FPS))
    ank = {sd: P[:, BI["foot_" + sd]] * (1 - w)[:, None] + C["settle_ank"][sd] * w[:, None] for sd in ("l", "r")}
    C["D"] = solve_legs(C["D"], C["pel"], C["root"], ank)
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    cn = detect_contacts(C["D"], P, FPS)
    for sd in ("l", "r"):
        for k in ("heel", "ball", "toe", "any"):
            if isinstance(C["contacts"][sd].get(k), np.ndarray):
                C["contacts"][sd][k][a:] = cn[sd][k][a:]
        # the planted end: both feet down on the last frames (the next clip starts planted)
        C["contacts"][sd]["any"][-3:] = True
    C["settle"]["restored"] = True
    C.pop("settle_ank", None)
    return C


def ease_out(C, seconds):
    """End a one-shot at rest: its last `seconds` are played over 2x as long, decelerating to zero
    velocity (source-time rate 1 -> 0, continuous at the start). The end pose is unchanged, so a hold
    made from it (hold_from) still meets it - but no longer as a wall."""
    F = C["D"].shape[0]
    K = max(2, min(F - 1, int(round(seconds * FPS))))
    a = F - 1 - K
    n = 2 * K
    x = np.arange(1, n + 1) / n
    tsrc = a + K * (1 - (1 - x) ** 2)
    R = resample(C, np.r_[np.arange(a + 1), tsrc])
    R["root"] = np.repeat(C["root"][:1], R["D"].shape[0], 0) if not C.get("loop") else C["root"]
    R["seconds"] = (R["D"].shape[0] - 1) / FPS
    R["ease_out"] = {"seconds": K / FPS, "played_s": n / FPS}
    return R


def smooth_feet(C, sides, sigma):
    """Low-pass the feet in the world (a one-frame pop: the capture's, or a lock release) and re-aim the
    legs at the smoothed ankles; the foot's own world rotation is low-passed too. Smoothing the legs'
    local rotations instead would shake a still foot whenever the trunk moves."""
    F = C["D"].shape[0]
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    ank = {sd: gauss_smooth(P[:, BI["foot_" + sd]], sigma) for sd in ("l", "r")}
    for sd in ("l", "r"):
        if sd not in sides:
            ank[sd] = P[:, BI["foot_" + sd]]
    D = C["D"].copy()
    for sd in sides:
        for b in ("foot_" + sd, "ball_" + sd):
            q = gauss_smooth(qcont(m2q(D[:, BI[b]])), sigma)
            q /= np.linalg.norm(q, axis=-1, keepdims=True)
            D[:, BI[b]] = q2m(q)
    C["D"] = solve_legs(D, C["pel"], C["root"], ank)
    return C


def joint_speed_report(C, names=("foot_l", "foot_r", "ball_l", "ball_r", "pelvis", "head")):
    """Max frame-to-frame speed and acceleration (m/s, m/s^2) and the speed on the last frame."""
    F = C["D"].shape[0]
    P = fk(C["D"], C["pel"], C["root"], np.zeros(F))
    out = {}
    for n in names:
        v = np.linalg.norm(np.diff(P[:, BI[n]], axis=0), axis=1) * FPS
        a = np.abs(np.diff(v)) * FPS if len(v) > 1 else np.zeros(1)
        out[n] = {"vmax": round(float(v.max()), 2), "amax": round(float(a.max()), 1), "amax_at_s": round(float(np.argmax(a) + 1) / FPS, 2),
                  "v_end": round(float(v[-1]), 3)}
    return out


def events_for(clip, C, P):
    """AnimNotify-style events and sync markers for UE (frames at 30 fps)."""
    ev = []
    F = C["D"].shape[0]
    for s, nm in (("l", "L"), ("r", "R")):
        for (i0, i1) in spans(C["contacts"][s]["any"]):
            if i0 > 0 or C["loop"]:
                ev.append({"name": f"Foot{nm}_Plant", "frame": int(i0), "kind": "sync"})
    if clip.get("release"):
        side = clip["release"]
        vs = {}
        for sd in ("l", "r"):
            hp = P[:, BI["hand_" + sd]] - C["root"]
            vs[sd] = gauss_smooth(np.linalg.norm(np.gradient(hp, axis=0), axis=1) * FPS, 1.0)
        if side == "auto":
            side = max(vs, key=lambda sd: vs[sd].max())
        v = vs[side]
        i = int(np.argmax(v))
        d = np.gradient(P[:, BI["hand_" + side]], axis=0)[i]
        ry = C["root_yaw"][i]
        ang = math.degrees(math.atan2(d[0], -d[1])) - math.degrees(ry)
        ev.append({"name": "Release", "frame": i, "time_s": round(i / FPS, 3), "kind": "notify", "side": side,
                   "hand_speed_mps": round(float(v[i]), 2), "throw_yaw_deg": round(ang, 1),
                   "throw_pitch_deg": round(math.degrees(math.atan2(d[2], np.linalg.norm(d[:2]))), 1)})
    for h in clip.get("hands", []):
        if h.get("side") == "auto_point":
            k = min(F - 1, int(round(h.get("at", 0) * FPS)))
            sd = C.get("point_side", "r")
            d = P[k, BI["middle_01_" + sd]] - P[k, BI["upperarm_" + sd]]
            ang = math.degrees(math.atan2(d[0], -d[1])) - math.degrees(C["root_yaw"][k])
            ev.append({"name": "PointHold", "frame": k, "time_s": round(k / FPS, 3), "kind": "notify",
                       "side": sd, "point_yaw_deg": round(ang, 1)})
    return sorted(ev, key=lambda e: e["frame"])


def process(clip, arm, cache, done):
    name = clip["name"]
    t0 = time.time()
    C = build_motion(clip, cache, done)
    done[name] = C
    met, P = measure(C)
    F = C["D"].shape[0]
    secs = (F - 1) / FPS
    speed = float(-(C["root"][-1, 1] - C["root"][0, 1]) / secs) if C["loop"] else 0.0
    side = float((C["root"][-1, 0] - C["root"][0, 0]) / secs) if C["loop"] else 0.0
    travel = (C["root"][-1, :2] - C["root"][0, :2]).tolist()
    yaw_change = float(np.degrees(C["root_yaw"][-1] - C["root_yaw"][0]))
    Lm = local_matrices(C["D"], P, C["root_yaw"])
    fbx = os.path.join(PEOPLE, "Anims", f"A_{name}.fbx")
    verr = None
    act = build_action(arm, "A_" + name, Lm)
    if not ARGS.no_export:
        export_fbx(arm, fbx)
        verr = verify_fbx(fbx, P, sorted({0, F // 3, (2 * F) // 3, F - 1}))
        arm.animation_data.action = act
    contacts = {}
    for s in ("l", "r"):
        contacts[s] = [[int(i0), int(i1 - 1)] for (i0, i1) in spans(C["contacts"][s]["any"])]
    src = clip.get("src") or (done.get(clip.get("mirror_of") or clip.get("hold_from"), {}).get("source_clip", {}).get("src"))
    entry = {
        "file": f"Anims/A_{name}.fbx" if not ARGS.no_export else None,
        "loop": bool(C["loop"]),
        "frames": int(F), "fps": FPS, "seconds": round(secs, 4),
        "speed_mps": round(speed, 4),
        "side_speed_mps": round(side, 4),
        "root_motion": ("linear" if abs(speed) > 0.05 else "none") if C["loop"] else
                       ("baked" if (np.linalg.norm(travel) > 0.02 or abs(yaw_change) > 2) else "none"),
        "travel_m": [round(x, 4) for x in travel] if not C["loop"] else None,
        "yaw_change_deg": round(yaw_change, 1) if not C["loop"] else None,
        "contacts": contacts,
        "events": events_for(clip, C, P),
        "tags": clip.get("tags", []),
        "states": clip.get("states", []),
        "source": {"take": src, "window_s": [round(x, 3) for x in C["src_window"]],
                   "license": clip.get("license"), "mirror_of": clip.get("mirror_of"),
                   "hold_from": clip.get("hold_from"), "retime": C.get("retime")},
        "notes": clip.get("notes", ""),
        "props": [prop_json(tr, C) for tr in (C.get("props") or [])],
        "qa": {
            "plant_slide_cm_s": {s: met["plant_slide"][s]["p95_cm_s"] for s in ("l", "r")},
            "penetration_cm": met["penetration_cm"],
            "toe_tip_pen_whole_cycle_cm": met["toe_pen_cm"],
            "boot_toe_pen_whole_cycle_cm": met["boot_toe_pen_cm"],
            "toe_clamp": C.get("toe_clamp"),
            "contact_float_cm": met["contact_float_cm"],
            "knee_max_extension": {s: round(met["knee"][s]["max_extension"], 4) for s in ("l", "r")},
            "knee_max_accel_deg_s2": {s: round(met["knee"][s]["max_accel_deg_s2"]) for s in ("l", "r")},
            "knee_pos_2nd_diff_cm": {s: round(met["knee"][s]["max_jerk_cm"], 2) for s in ("l", "r")},
            "seam_pos_cm": met.get("seam_pos_cm"), "seam_accel_ratio": met.get("seam_accel_ratio"),
            "loop_match": C.get("loop_match"),
            "steps_per_min": met.get("steps_per_min"),
            "pelvis_drop_max_cm": round(C["lock"]["pelvis_drop_max_m"] * 100, 2),
            "body_penetration_cm": round(met["body_penetration_cm"], 2),
            "body_lift_max_cm": round(C["lock"].get("body_lift_max_m", 0) * 100, 2),
            "ground_shift_cm": round(C["lock"]["ground_shift_m"] * 100, 2),
            "fbx_roundtrip_err_mm": round(verr * 1000, 3) if verr is not None else None,
            "scale_to_target": round(C["stats"]["scale_to_target"], 4),
            "settle": C.get("settle"),
            "stand": met.get("stand"),
            "gait": gait_qa(C, met, P) if C["loop"] and abs(speed) > 0.05 else None,
            "ground_skinned": (C.get("ground") or {}).get("after") or
                              (ground_report(C) if "knockdown" in " ".join(clip.get("tags", [])) else None),
            "joint_speed": joint_speed_report(C) if "knockdown" in " ".join(clip.get("tags", [])) else None,
            "ease_out": C.get("ease_out"),
        },
    }
    for tr in (C.get("props") or []):
        if "release_frame" in tr:
            i = tr["release_frame"]
            entry["events"].append({"name": "Release", "frame": int(i), "time_s": round(i / FPS, 3), "kind": "notify",
                                    "prop": tr["id"], "side": tr["hand"], "prop_speed_mps": tr.get("release_speed_mps"),
                                    "hand_speed_mps": tr.get("release_hand_speed_mps")})
        if "whirl" in tr:
            i = int(round(tr["whirl"]["t0"] * FPS))
            entry["events"].append({"name": "WindUp", "frame": i, "time_s": round(i / FPS, 3), "kind": "notify",
                                    "prop": tr["id"], "note": "the whirr starts (IMPL_M2 C4 wind-up tell)"})
    if C.get("impact_frame") is not None:
        i = C["impact_frame"]
        entry["events"].append({"name": "Impact", "frame": int(i), "time_s": round(i / FPS, 3), "kind": "notify"})
    entry["events"] = sorted(entry["events"], key=lambda e: e["frame"])
    if C.get("aim_grid"):
        entry["aim_grid"] = C["aim_grid"]
    if C.get("chain"):
        entry["source"]["chain"] = C["chain"]
    if not ARGS.no_render:
        title = f"{name}  [{'loop' if C['loop'] else 'one-shot'} {entry['seconds']:.2f}s" + \
                (f", {speed:.2f} m/s" if C["loop"] else f", root {np.linalg.norm(travel):.2f} m {yaw_change:+.0f} deg") + \
                f"]  {src} @ {C['src_window'][0]:.2f}-{C['src_window'][1]:.2f}s" + (" MIRRORED" if C.get("mirror") else "")
        render_strip(arm, name, C, P, entry["qa"], os.path.join(PEOPLE, "Previews", f"anim_{name}.png"),
                     clip.get("tiles", 10 if not C.get("aim_grid") else len(C["aim_grid"]["poses"])), title,
                     props=C.get("props") or [], views=clip.get("views"))
    log(f"{name}: {F} frames, {entry['seconds']:.2f}s, speed {speed:.3f} m/s, travel {travel} yaw {yaw_change:.1f}, "
        f"events {[(e['name'], e['frame']) for e in entry['events'] if e['kind'] != 'sync']}, "
        f"qa {json.dumps(entry['qa'])} ({time.time() - t0:.1f}s)")
    return entry


def gait_qa(C, met, P):
    """Crit round 3: cadence, step, stance (ground contact) time, peak swing knee bend and trunk lean
    of a locomotion loop, on the 1.78 m reference (bodies scale the step by their leg ratio)."""
    F = C["D"].shape[0]
    secs = (F - 1) / FPS
    v = float(np.linalg.norm(C["root"][-1, :2] - C["root"][0, :2]) / secs)
    spm = met.get("steps_per_min")
    cd = []
    for s in ("l", "r"):
        for a, b in spans(C["contacts"][s]["any"][:-1]):
            if a > 0 and b < F - 1:
                cd.append((b - a) / FPS)
    yaw = heading(C["D"])
    fw = np.stack([np.sin(yaw), -np.cos(yaw), 0 * yaw], 1)
    tv = P[:, BI["neck_01"]] - P[:, BI["pelvis"]]
    lean = np.degrees(np.arctan2((tv * fw).sum(1), tv[:, 2]))
    return {"speed_mps": round(v, 2), "steps_per_min": spm, "step_m": round(v * 60 / spm, 2) if spm else None,
            "stance_s": round(float(np.median(cd)), 3) if cd else None,
            "knee_max_deg": {s: round(met["knee"][s]["max_bend_deg"]) for s in ("l", "r")},
            "trunk_lean_deg": round(float(lean.mean()), 1), "cycles": round((spm or 0) * secs / 120.0, 2)}


def transition_table(pairs, done):
    """Pose distance between the last frame of A and frame 0 of B, both relative to their roots:
    what a blend would have to hide (pelvis and feet in cm, heading in deg, worst bone rotation)."""
    out = []
    for a, b in pairs:
        if a not in done or b not in done:
            continue
        A, B = done[a], done[b]
        ia = A["D"].shape[0] - 1
        Da, pa = rel_D(A, ia)
        Db, pb = rel_D(B, 0)
        Pa = fk(Da[None], pa[None], np.zeros((1, 3)), np.zeros(1))[0]
        Pb = fk(Db[None], pb[None], np.zeros((1, 3)), np.zeros(1))[0]
        La, Lb = to_local(Da[None])[0], to_local(Db[None])[0]
        rd = [math.degrees(math.acos(np.clip((np.trace(La[i].T @ Lb[i]) - 1) / 2, -1, 1))) for i in range(NB) if BN[i] != "Root"]
        ha, hb = heading(Da[None])[0], heading(Db[None])[0]
        out.append({"from": a, "to": b,
                    "pelvis_cm": round(float(np.linalg.norm(Pa[BI["pelvis"]] - Pb[BI["pelvis"]])) * 100, 1),
                    "foot_l_cm": round(float(np.linalg.norm(Pa[BI["foot_l"]] - Pb[BI["foot_l"]])) * 100, 1),
                    "foot_r_cm": round(float(np.linalg.norm(Pa[BI["foot_r"]] - Pb[BI["foot_r"]])) * 100, 1),
                    "heading_deg": round(float(np.degrees((ha - hb + math.pi) % (2 * math.pi) - math.pi)), 1),
                    "max_bone_rot_deg": round(max(rd), 1)})
    return out


def clip_order(clips):
    """Dependencies first (mirror_of, hold_from, start_from, settle_into)."""
    by = {c["name"]: c for c in clips}
    out, seen = [], set()

    def visit(c):
        if c["name"] in seen:
            return
        seen.add(c["name"])
        for k in ("mirror_of", "hold_from", "start_from", "settle_into", "end_into", "aim_from"):
            if c.get(k) in by:
                visit(by[c[k]])
        out.append(c)
    for c in clips:
        visit(c)
    return out


def main():
    os.makedirs(os.path.join(PEOPLE, "Anims"), exist_ok=True)
    os.makedirs(os.path.join(PEOPLE, "Previews"), exist_ok=True)
    if ARGS.overview:
        overview(ARGS.overview)
        return
    defs = json.load(open(ARGS.defs))
    clips = defs["clips"]
    want = None if ARGS.clips == "all" else set(ARGS.clips.split(","))
    if want:      # dependencies are built (not exported again) when a dependent clip is asked for
        by = {c["name"]: c for c in clips}
        need = set(want)
        grow = True
        while grow:
            grow = False
            for n in list(need):
                for k in ("mirror_of", "hold_from", "start_from", "settle_into", "end_into", "aim_from"):
                    d = by.get(n, {}).get(k)
                    if d and d not in need:
                        need.add(d)
                        grow = True
    arm = get_ref()
    lib_path = os.path.join(PEOPLE, "anims.json")
    lib = json.load(open(lib_path)) if os.path.exists(lib_path) else {}
    lib.setdefault("clips", {})
    cache, done = {}, {}
    if not ARGS.no_export:
        export_ref_skeleton(arm, os.path.join(PEOPLE, "Anims", "SK_People_Ref.fbx"))
    for c in clip_order(clips):
        if want and c["name"] not in need:
            continue
        src_key = c.get("src") or ""
        c.setdefault("license", defs["licenses"].get(src_key.split("/")[0]) if src_key else None)
        if want and c["name"] not in want:
            done[c["name"]] = build_motion(c, cache, done)
            continue
        lib["clips"][c["name"]] = process(c, arm, cache, done)
    lib["about"] = ("People clip library (Tools/People/retarget.py). One FBX per clip, armature only, for the "
                    "shared people USkeleton (Data/People/Anims/SK_People_Ref.fbx). 30 fps; loops have frame N == "
                    "frame 0. Root bone: locomotion loops carry straight constant-speed root motion (speed_mps; "
                    "negative = backwards); in-place loops keep the root still under the mean of the feet; one-shots "
                    "carry their travel and turn on the Root (root_motion 'baked': enable root motion on the "
                    "UAnimSequence) and start at the origin facing forward. Facing -Y in Blender (UE: +X after the "
                    "usual -90 deg mesh yaw). contacts: [first,last] frame spans per foot. events: Foot*_Plant are "
                    "sync markers (UE Sync Markers for blendspace/stride sync), Release / PointHold are AnimNotifies "
                    "(throw_yaw_deg / point_yaw_deg: direction relative to the root's facing, + = to the figure's "
                    "left). transitions: what a blend has to hide between chained clips. body_scale: per-body root "
                    "motion scale and natural play rate (feet do not slide when root motion is scaled with the leg).")
    lib["skeleton"] = {"rig": "MPFB game_engine", "bones": NB, "stature_m": SPEC["stature_m"],
                       "export": SPEC["export"]}
    lib["state_map"] = defs.get("state_map", {})
    lib["locomotion_set"] = defs.get("locomotion_set", {})
    for k, v in lib["locomotion_set"].items():
        for pt in v.get("points", []):
            if pt.get("clip") in lib["clips"]:
                pt["speed_mps"] = lib["clips"][pt["clip"]]["speed_mps"]
    lib["clips"] = {k: lib["clips"][k] for k in [c["name"] for c in clips] if k in lib["clips"]}
    new_t = transition_table(defs.get("transitions", []), done)
    if want:      # a partial run refreshes only the pairs it could build
        keep = {(t["from"], t["to"]): t for t in lib.get("transitions", [])}
        keep.update({(t["from"], t["to"]): t for t in new_t})
        new_t = [keep[(a, b)] for a, b in defs.get("transitions", []) if (a, b) in keep]
    lib["transitions"] = new_t
    for t in lib["transitions"]:
        log("transition", json.dumps(t))
    lib["body_scale"] = body_scale_table(defs.get("gait_speeds", {}), lib["clips"])
    lib["sockets"] = socket_table()
    for k in ("sequences", "fidget_pool", "body_sets", "integration"):
        if k in defs:
            lib[k] = defs[k]
    json.dump(lib, open(lib_path, "w"), indent=1)
    log("wrote", lib_path)


def socket_table():
    """The prop sockets for the people USkeleton (crit round 2). UE: add them in the Skeleton editor
    (or in code from the ref pose): the transform is given relative to the hand bone in Blender bone
    space, and as the reference-pose component transform (Blender armature axes, metres)."""
    out = {}
    for s in ("l", "r"):
        S = socket_rest(s)
        rel = np.linalg.inv(BREST[BI["hand_" + s]]) @ S
        out[f"hand_{s}_prop"] = {
            "bone": "hand_" + s, "rel_to_bone_blender": rel.round(5).tolist(), "rest_armature_m": S.round(5).tolist(),
            "axes": "origin at the centre of the closed fist (where a 4 cm pole passes); X = grip axis "
                    "(index -> little finger), Y = palm normal (into the grip), Z = X x Y",
            "props": "fleyg_pole, hand_net, horn, stick (and the off hand on a pole: IK to grips_m_along_axis)"}
    return out


def body_scale_table(gait=None, clips=None):
    """Per body: the clips were solved on the 1.78 m reference. With UE's pelvis translation set to
    AnimationScaled, a body with legs k x the reference takes k x the stride: scale the root motion by
    k (no foot slide at any play rate); dynamic similarity (equal Froude number) puts its natural
    cadence at play rate 1/sqrt(k), so its speed is sqrt(k) x the clip speed at that rate."""
    p = os.path.join(PEOPLE, "cast_built.json")
    if not os.path.exists(p):
        return {}
    cast = json.load(open(p))
    out = {}
    for cid, c in cast.items():
        h = c.get("measured_height_m") or c.get("height_m")
        if not h:
            continue
        k = h / SPEC["stature_m"]
        out[cid] = {"height_m": h, "leg_ratio": round(k, 4), "root_motion_scale": round(k, 4),
                    "natural_play_rate": round(1 / math.sqrt(k), 4), "speed_factor_at_natural_rate": round(math.sqrt(k), 4)}
        # crit round 2 (item 12): design speeds scale with the leg, played at rate 1 with the root motion
        # scaled by k: the cadence stays the capture's, the step shrinks with the leg (no lunge)
        fem = c.get("id", cid) in (gait or {}).get("female_bodies", [])
        sp = {}
        for g, cl in ((gait or {}).get("female" if fem else "male", {})).items():
            if clips and cl in clips:
                v = clips[cl]["speed_mps"] * k
                cap = (gait or {}).get("caps_mps", {}).get(("female_" if fem else "") + g)
                sp[g] = {"clip": cl, "speed_mps": round(min(v, cap) if cap else v, 3),
                         "play_rate": round(min(1.0, cap / v) if cap and v > cap else 1.0, 3)}
        if sp:
            out[cid]["gait"] = sp
            out[cid]["set"] = "female" if fem else "male"
    return out


if not os.environ.get("RT_NOMAIN"):
    main()

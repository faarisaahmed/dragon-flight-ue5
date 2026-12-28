"""Shared names, paths and small helpers of the heads pipeline."""
import json, os
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
CACHE = os.path.join(ROOT, "Data/Photoreal/_cache/heads"); BASE = os.path.join(CACHE, "base")
PARTS = os.path.join(ROOT, "Data/Photoreal/People/parts"); TEX = os.path.join(PARTS, "textures")
REVIEW = os.path.join(ROOT, "Data/Photoreal/_review/heads")
IDS = ["tiund_lagleader", "tiund_netthrower", "tiund_thrownetter", "tiund_hornman", "tiund_smokeman", "tiund_watch",
       "islander_woman", "islander_oldman", "islander_gaelwoman"]


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def weights(ob, W, bones, top=4):
    """Vertex groups in rig order, at most `top` influences, normalised."""
    W = np.where(W >= -np.sort(-W, 1)[:, top - 1:top], W, 0); W = np.where(W < 0.01, 0, W); W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    for i, b in enumerate(bones):
        g = ob.vertex_groups.new(name=b)
        for v in np.nonzero(W[:, i])[0]:
            g.add([int(v)], float(W[v, i]), "REPLACE")


def hide_groups(ob, V, W, bones, heads):
    """hide_*: skin that may be deleted when clothing covers it (weight 1 = inside the region)."""
    ix = {b: i for i, b in enumerate(bones)}
    def s(names): return W[:, [ix[n] for n in names if n in ix]].sum(1)
    hz = lambda b: heads[ix[b]]
    fingers = [b for b in bones if b.split("_")[0] in ("index", "middle", "ring", "pinky", "thumb")]
    head = s(["head"]); neckz = hz("neck_01")[2]
    arm_t = np.zeros(len(V)); fore_t = np.zeros(len(V))
    for sd in "lr":
        a, b = hz("lowerarm_" + sd), hz("hand_" + sd); ax = (b - a) / np.dot(b - a, b - a)
        side = V[:, 0] * a[0] > 0
        t = (V - a) @ ax; fore_t = np.where(side, t, fore_t)
    hand = s(["hand_l", "hand_r"] + fingers)
    armw = s(["upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r"]) + hand
    leg = s(["thigh_l", "thigh_r", "calf_l", "calf_r"]); foot = s(["foot_l", "foot_r", "ball_l", "ball_r"])
    knee = (hz("calf_l")[2] + hz("calf_r")[2]) / 2
    torso = s(["pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r"])
    isarm = armw > .5
    R = {"hide_torso": (torso > .5) & (V[:, 2] < neckz - .02), "hide_collar": (V[:, 2] >= neckz - .02) & (head < .5) & ~isarm & (V[:, 2] < neckz + .035),
         "hide_upperarm": isarm & (fore_t < 0.05), "hide_forearm": isarm & (fore_t >= 0.05) & (fore_t < 0.86),
         "hide_wrist": isarm & (fore_t >= .86) & (fore_t < .97), "hide_hand": isarm & (fore_t >= .97),
         "hide_thigh": (leg > .5) & (V[:, 2] > knee) & (torso <= .5), "hide_shin": (leg > .5) & (V[:, 2] <= knee), "hide_foot": foot > .5}
    for k, m in R.items():
        g = ob.vertex_groups.new(name=k); g.add([int(i) for i in np.nonzero(m)[0]], 1.0, "REPLACE")

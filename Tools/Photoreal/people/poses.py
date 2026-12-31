"""How much of each pose shape (settle.py: pose_sit, pose_cower, pose_kneel_tend) a pose of the bones asks for.

Read off the legs alone: thighs and calves against the pelvis, compared with the frame the shape was made for. 1 up to 15 degrees away (all frames of the clip itself),
0 from 32 degrees on. view.py (and with it the full scenes) drives the shapes so. For the engine the same numbers are written out per clip and frame:

  bl.py --cmd <C.PY> Tools/Photoreal/people/poses.py      -> Data/Photoreal/People/pose_shapes.json   (curves named like the shapes; a Pose Driver on the four bones does the same)
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "outfits")]
import common as C  # noqa: E402

POSES = {"sit": 60, "cower": 60, "kneel_tend": 20}
LEGS = ("thigh_l", "thigh_r", "calf_l", "calf_r")
NEAR, FAR = 15.0, 32.0
_REF = {}


def legs(bi, S):
    """Turn of the four bones since the rest pose, seen from the pelvis. S: skinning matrices (bones, 4, 4)."""
    p = S[bi["pelvis"]][:3, :3]; return np.stack([p.T @ S[bi[b]][:3, :3] for b in LEGS])


def share(bi, S):
    if not _REF:
        from body import Body
        B = Body("islander_oldman"); _REF.update({k: legs(B.bi, B.skinmats(B.clip_loc(k, f))) for k, f in POSES.items()})
    q = legs(bi, np.asarray(S)); r = {}
    for k, R in _REF.items():
        a = np.degrees(np.arccos(np.clip((np.einsum("nij,nij->n", R, q) - 1) / 2, -1, 1))); t = np.clip((FAR - np.sqrt((a ** 2).mean())) / (FAR - NEAR), 0, 1); r[k] = float(t * t * (3 - 2 * t))
    s = sum(r.values()); return {k: v / max(s, 1.0) for k, v in r.items()}


if __name__ == "__main__":
    import body
    B = body.Body("islander_oldman"); c = dict(body.clips()); f = os.path.join(C.ROOT, "Data", "Photoreal", "_cache", "scenes", "clips.npz")
    if os.path.exists(f):
        z = np.load(f); c.update({k: z[k] for k in z.files if k not in ("bones", "ref_pelvis")}); body._CL.update(c)
    out = {}
    for k, v in c.items():
        if k in ("bones", "ref_pelvis"):
            continue
        w = [share(B.bi, B.skinmats(B.clip_loc(k, i))) for i in range(len(v))]; w = {f"pose_{p}": [round(q[p], 3) for q in w] for p in POSES}; w = {p: q for p, q in w.items() if max(q) > 0.01}; out[k] = dict(frames=len(v), curves=w)
        if w:
            print(k, {p: (min(q), max(q)) for p, q in w.items()})
    json.dump(dict(about="Weights of the pose shapes (morph targets) per clip and frame; a clip without curves uses none. Made by Tools/Photoreal/people/poses.py.", bones=LEGS, seen_from="pelvis", full_within_degrees=NEAR, none_beyond_degrees=FAR, made_for=POSES, clips=out), open(os.path.join(C.OUT, "pose_shapes.json"), "w"), indent=0)

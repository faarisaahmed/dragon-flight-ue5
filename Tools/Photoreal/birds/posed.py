"""A skinned bird bent the way the game bends it, for quick looks. python3 posed.py <name> <out name> stoop|tuck|up|down|glide

The stoop is DragonFalcon.cpp's own: humerus swept back 38 degrees and lowered 14, forearm forward 40, hand back 55. tuck is what we would
set there: the tightest angles at which the wing still lies closed (with four bones to a wing the secondaries cannot fan in any further)."""
import json
import os
import sys

import numpy as np

import avian as A

POSES = dict(stoop=[(38, -14), (-40, 0), (55, 0), (0, 0)], tuck=[(72, -14), (-60, 0), (75, 0), (4, 0)], up=[(0, 38), (0, -10), (10, 9), (0, 10)], down=[(0, -34), (0, 9), (0, -9), (0, -9)], glide=[(0, 6), (0, 0), (16, 0), (0, 0)])


def rot(sweep, lift, g):
    a, b = np.radians(sweep) * g, np.radians(lift) * g
    Z = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    X = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    return Z @ X


def bend(z, pose):
    me = json.loads(str(z["meta"]))
    rig, W, v, n = me["rig"]["bones"], z["W"].astype(float), z["v"].astype(float), z["n"].astype(float)
    M, head = {}, {b[0]: np.array(b[1], float) for b in rig}
    for name, h, t, p in rig:
        R0, T0 = M.get(p, (np.eye(3), np.zeros(3)))
        D = np.eye(3)
        for i, k in enumerate(("humerus", "forearm", "hand", "primaries")):
            if name[:-2] == k:
                D = rot(*POSES[pose][i], 1 if name.endswith("_l") else -1)
        h = np.array(h, float)
        R = R0 @ D
        M[name] = (R, R0 @ h + T0 - R @ h)
    s = np.maximum(W.sum(1, keepdims=True), 1e-6)
    V, N = np.zeros_like(v), np.zeros_like(n)
    for i, b in enumerate(me["bones"]):
        R, T = M[b]
        w = W[:, i:i + 1] / s
        V += w * (v @ R.T + T)
        N += w * (n @ R.T)
    return V, N


if __name__ == "__main__":
    a, b, p = sys.argv[1:4]
    z = np.load(os.path.join(A.CACHE, a + ".npz"))
    d = {k: z[k] for k in z.files}
    d["v"], d["n"] = (x.astype(np.float32) for x in bend(z, p))
    np.savez(os.path.join(A.CACHE, b + ".npz"), **d)

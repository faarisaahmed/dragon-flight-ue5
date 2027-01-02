"""The bodies and clips as plain numpy: posing the way Unreal plays the clips, skinning, collision clouds."""
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "outfits")
_CL = {}


def raw():
    """the game's clips as they are in Data/People/Anims"""
    d = {}
    for p in (os.path.join(CACHE, "clips.npz"), os.path.join(ROOT, "Data", "Photoreal", "_cache", "scenes", "clips.npz")):
        if os.path.exists(p):
            z = np.load(p); d.update({k: z[k] for k in z.files})
    return d


class Clips(dict):
    """What people/stance.py made anew stays, also when somebody lays the game's clips over it."""
    held = ()

    def update(s, *a, **k):
        for q, v in dict(*a, **k).items():
            if q not in s.held:
                s[q] = v


def clips():
    global _CL
    if not _CL:
        _CL = Clips(raw()); f = os.environ.get("PR_STANCE") or os.path.join(ROOT, "Data", "Photoreal", "People", "Anims", "stance.npz")          # PR_STANCE: a trial
        if os.path.exists(f) and os.environ.get("STANCE") != "0":
            z = np.load(f); new = {k: z[k] for k in z.files if k != "bones"}; _CL.update(new); _CL.held = tuple(new)
    return _CL


def vnormals(co, F):
    n = np.zeros_like(co)
    f = np.cross(co[F[:, 1]] - co[F[:, 0]], co[F[:, 2]] - co[F[:, 0]])
    for k in range(3):
        np.add.at(n, F[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def subdivide(co, F, attrs=()):
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    u, inv = np.unique(np.sort(e, 1), axis=0, return_inverse=True)
    m = len(F)
    a, b, c = (inv.ravel()[k * m:(k + 1) * m] + len(co) for k in range(3))
    F2 = np.concatenate([np.stack(t, 1) for t in ((F[:, 0], a, c), (F[:, 1], b, a), (F[:, 2], c, b), (a, b, c))])
    out = [np.concatenate([q, 0.5 * (q[u[:, 0]] + q[u[:, 1]])]) for q in (co, *attrs)]
    return out[0], F2.astype(np.int32), out[1:]


class Body:
    def __init__(self, cid):
        z = np.load(os.path.join(CACHE, "bodies", cid + ".npz"))
        self.id = cid
        self.co, self.tri, self.W = z["co"].astype(float), z["tri"], z["W"].astype(float)
        self.bones = [str(b) for b in z["bones"]]
        self.bi = {b: i for i, b in enumerate(self.bones)}
        self.parent, self.rest = z["parent"], z["rest"].astype(float)
        self.head, self.tail = z["head"], z["tail"]
        self.L = {k[2:]: (float(z[k]) if z[k].ndim == 0 else z[k]) for k in z.files if k.startswith("L_")}
        self.ex = {k[3:]: (z[k], z["ext_" + k[3:]]) for k in z.files if k.startswith("ex_")}
        self.loc = np.array([np.linalg.inv(self.rest[p]) @ self.rest[i] if p >= 0 else self.rest[i] for i, p in enumerate(self.parent)])
        self.restinv = np.linalg.inv(self.rest)

    def H(self, b):
        return self.head[self.bi[b]]

    def world(self, loc):
        M = np.zeros_like(loc)
        for i, p in enumerate(self.parent):
            M[i] = M[p] @ loc[i] if p >= 0 else loc[i]
        return M

    def clip_loc(self, clip, f, keep_root=False):
        """Bone locals of a clip frame on this body, as UE plays it (rotations unchanged, own bone lengths, pelvis scaled)."""
        c = clips()
        names = [str(b) for b in c["bones"]]
        A = c[clip]
        A = A[int(f) % len(A)]
        out = self.loc.copy()
        k = np.linalg.norm(self.loc[self.bi["pelvis"]][:3, 3]) / np.linalg.norm(c["ref_pelvis"])
        for j, n in enumerate(names):
            i = self.bi[n]
            out[i, :3, :3] = A[j, :3, :3] / np.linalg.norm(A[j, :3, :3], axis=0)
            if n == "pelvis":
                out[i, :3, 3] = A[j, :3, 3] * k
            if n == "Root":
                out[i, :3, 3] = A[j, :3, 3] if keep_root else (0, 0, A[j, 2, 3])
        return out

    def skinmats(self, loc=None):
        return self.world(self.loc if loc is None else loc) @ self.restinv

    def drape_loc(self, k=1.0):
        """Rest pose, arms and hands brought to where the idle clip holds them (k = how far)."""
        from scipy.spatial.transform import Rotation as R
        idle = self.clip_loc("idle", 0)
        out = self.loc.copy()
        for s in "lr":
            for b in ("clavicle", "upperarm", "lowerarm"):
                i = self.bi[f"{b}_{s}"]
                r0 = R.from_matrix(self.loc[i, :3, :3])
                d = (r0.inv() * R.from_matrix(idle[i, :3, :3])).as_rotvec()
                out[i, :3, :3] = (r0 * R.from_rotvec(d * max(k, 0))).as_matrix()
            if k < 0:   # lifted sideways instead (k = -1: 35 degrees)
                i = self.bi[f"upperarm_{s}"]
                pr = self.world(out)[self.parent[i], :3, :3]
                w = pr @ out[i, :3, :3]
                out[i, :3, :3] = pr.T @ R.from_euler("y", 35 * k * (1 if s == "l" else -1), degrees=True).as_matrix() @ w
        return out


def lbs(S, W, co):
    M = np.einsum("nb,bij->nij", W, S[:, :3, :])
    return np.einsum("nij,nj->ni", M[:, :, :3], co) + M[:, :, 3]


def unlbs(S, W, co):
    M = np.einsum("nb,bij->nij", W, S[:, :3, :])
    return np.linalg.solve(M[:, :, :3], (co - M[:, :, 3])[..., None])[..., 0]


def lbs_n(S, W, n):
    M = np.einsum("nb,bij->nij", W, S[:, :3, :3])
    q = np.einsum("nij,nj->ni", M, n)
    return q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-9)

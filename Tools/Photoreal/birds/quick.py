"""Instant picture of finished workshop meshes (npz + textures), without Blender.
    quick.py out.jpg name az el x y z width [az el x y z width ...]     centimetres; exact normals are not shown, colour and shape are."""
import json
import os
import sys

import cv2
import numpy as np

from scanlib import W, splat


def cloud(name, n=5_000_000):
    z = np.load(os.path.join(W, name + ".npz"))
    meta = json.loads(str(z["meta"]))
    v, nn, uv, f, m = (z[k] for k in ("v", "n", "uv", "f", "m"))
    r = np.random.default_rng(1)
    ar = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    k = r.choice(len(f), n, p=ar / ar.sum())
    a, b = r.random(n), r.random(n)
    q = a + b > 1
    a, b = np.where(q, 1 - a, a), np.where(q, 1 - b, b)
    w = np.stack([1 - a - b, a, b], 1)
    it = lambda x: np.einsum("ij,ijk->ik", w, x[f[k]])  # noqa: E731
    P, N, U = it(v), it(nn), it(uv)
    C, A = np.zeros((n, 3), np.float32), np.ones(n, bool)
    for i, t in enumerate(meta["tex"]):
        im = cv2.imread(t + "_BaseColor.png", -1)
        s = m[k] == i
        h, wd = im.shape[:2]
        x, y = np.clip((U[s, 0] * wd).astype(int), 0, wd - 1), np.clip(((1 - U[s, 1]) * h).astype(int), 0, h - 1)
        c = im[y, x]
        C[s] = c[:, 2::-1] / 255.0
        if im.shape[2] == 4:
            A[s] = c[:, 3] > 110
        nm = cv2.imread(t + "_Normal.png", 1)[y, x][:, ::-1] / 127.5 - 1
        C[s] *= np.clip(0.62 + 0.38 * nm[:, 2:3] + 0.25 * nm[:, 1:2], 0.3, 1.15)      # a hint of the relief
    return P[A], N[A], C[A]


if __name__ == "__main__":
    out, name, a = sys.argv[1], sys.argv[2], list(map(float, sys.argv[3:]))
    cl = cloud(name)
    ims = []
    for i in range(0, len(a), 6):
        im = splat(cl[0], np.abs(1) * cl[1], cl[2], a[i], a[i + 1], size=760, box=(np.array(a[i + 2:i + 5]) * 0.01, a[i + 5] * 0.01), shade=0.45, grid=a[i + 5] / 1000)
        ims.append(im)
    c = min(3, len(ims))
    ims += [np.full_like(ims[0], 255)] * (-len(ims) % c)
    cv2.imwrite(out, np.concatenate([np.concatenate(ims[i:i + c], 1) for i in range(0, len(ims), c)])[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])

"""Quick look with the real textures (fast.py), and the cameras used while iterating."""
import os

import numpy as np
import torch
from PIL import Image

import fast
import lib
import rock as R
from geo import DEV

Image.MAX_IMAGE_PIXELS = None
KIT = os.path.join(lib.ROOT, "Data/Photoreal/Cliffs")
_tex = {}


def tex(name, n, d=None):
    if (name, n) not in _tex:
        d = d or f"rock/T_Basalt{name}"
        D = Image.open(os.path.join(KIT, d + "_D.jpg")).resize((n, n), Image.BOX)
        M = Image.open(os.path.join(KIT, d + "_N.jpg")).resize((n, n), Image.BOX)
        a = np.concatenate([lib.lin(np.asarray(D, "f4") / 255), np.asarray(M, "f4") / 127.5 - 1], -1)
        _tex[name, n] = torch.tensor(a, device=DEV)
    return _tex[name, n]


def shade(M, n=2048, flat=False):
    """M: dict(P, N, UV metres, F, tint, wet, mat per tri, tiles {mat: (texture name, metres, dir)})."""
    P, N, UV, F, tint, wet, mat = M["P"], M["N"], M["UV"], M["F"], M["tint"], M["wet"], M["mat"]

    def f(t, B, pos):
        ix = [F[t, i].long() for i in range(3)]
        it = lambda a: sum(a[ix[i]] * B[:, i:i + 1] for i in range(3))
        nn, uv, c, w = it(N), it(UV), it(tint), it(wet[:, None])[:, 0]
        nn = nn / nn.norm(dim=1, keepdim=True).clamp(min=1e-9)
        e1, e2 = P[ix[1]] - P[ix[0]], P[ix[2]] - P[ix[0]]
        d1, d2 = UV[ix[1]] - UV[ix[0]], UV[ix[2]] - UV[ix[0]]
        det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        sg = torch.sign(det)[:, None]
        tg = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * sg
        tg = tg - nn * (tg * nn).sum(1, keepdim=True)
        tg = tg / tg.norm(dim=1, keepdim=True).clamp(min=1e-12)
        bt = torch.cross(nn, tg, dim=1) * sg
        s = torch.full((len(t), 6), .4, device=DEV)
        for k, (name, size, d) in M["tiles"].items():
            i = torch.nonzero(mat[t] == k)[:, 0]
            if len(i):
                s[i] = lib.sample(tex(name, n, d), uv[i] / size)
        m = s[:, 3:]
        n2 = tg * m[:, :1] + bt * m[:, 1:2] + nn * m[:, 2:3].clamp(min=.1)
        n2 = n2 / n2.norm(dim=1, keepdim=True)
        a = c / .4 * (torch.full_like(c, .4) if flat else s[:, :3])
        return dict(albedo=a * (1 - .0 * w[:, None]), normal=n2, rough=(.85 - .5 * w))
    return f

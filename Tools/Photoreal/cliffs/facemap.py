"""How far back each piece's face stands (metres, dark = far back) seen square on, from the finished shape only: python3 facemap.py out.png name ...
For the design of gullies and spurs; no mesh, no texture."""
import sys

import numpy as np
import torch
from PIL import Image

import kit
import make
import zlib
from strata import T
from geo import DEV


def shaded(D, st):
    """clay from a depth map: sun from the upper left"""
    gx, gz = np.gradient(D, st)
    n = np.stack([-gx, -np.ones_like(D), -gz], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    s = np.array([-.55, -.55, .62]); s /= np.linalg.norm(s)
    return np.clip(n @ -s * -1, 0, 1)


class Probe(make.Build):
    def rock(self, K, lo, hi, h, tris, look, **k):
        st = .2
        xs, zs, ys = np.arange(lo[0], hi[0], st), np.arange(max(lo[2], -3), hi[2], st), np.arange(lo[1], hi[1], .2)
        D = np.full((len(xs), len(zs)), 60., "f4")
        X_, Z_ = np.meshgrid(xs, zs, indexing="ij")
        x, z = T(X_.reshape(-1)), T(Z_.reshape(-1))
        d = torch.full_like(x, 60.)
        for y in ys:
            o = torch.nonzero(d > 59.)[:, 0]
            if not len(o):
                break
            s = K.S(torch.stack([x[o], torch.full_like(x[o], float(y)), z[o]], 1)) < 0
            d[o[s]] = float(y)
        self.D = d.view(D.shape).cpu().numpy()
        self.st = st
        raise StopIteration


out, names = sys.argv[1], sys.argv[2:]
ims = []
for n in names:
    b = Probe(n, zlib.crc32(n.encode()) % 100000)
    try:
        kit.PIECES[n](b, .2, 1000)
    except StopIteration:
        pass
    a = shaded(b.D, b.st)
    v = np.where(b.D > 50, 1., np.clip(1 - (b.D + 6) / 30, 0, 1))
    q = np.stack([np.where(b.D > 50, .75, a), v], 0)
    ims.append(np.concatenate([np.flipud(q[0].T), np.flipud(q[1].T)], 1))
H, W = max(i.shape[0] for i in ims), max(i.shape[1] for i in ims)
Image.fromarray((np.concatenate([np.pad(i, ((H - i.shape[0], 0), (0, W - i.shape[1])), constant_values=.3) for i in ims], 0) * 255).astype("u1")).save(out)

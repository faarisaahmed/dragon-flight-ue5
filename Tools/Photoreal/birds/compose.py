"""Flock birds cut at the shoulders into body and two wings. -> npz for glb.py

    python3 compose.py flock gannet|kittiwake
"""
import json
import os
import sys

import numpy as np

import avian as A

ark = np.array


def load(name):
    z = np.load(os.path.join(A.CACHE, name + ".npz"))
    return {k: z[k] for k in z.files if k != "meta"}, json.loads(str(z["meta"]))


def save(out, v, n, uv, f, m, mats, tex):
    np.savez(os.path.join(A.CACHE, out + ".npz"), v=v.astype(np.float32), n=n.astype(np.float32), uv=uv.astype(np.float32), f=f.astype(np.int32), m=m.astype(np.int32), W=np.zeros((len(v), 0)),
             meta=json.dumps(dict(mats=mats, tex=tex, bones=[])))
    print(out, len(f), "tris", np.round(np.ptp(v, 0), 3), flush=True)


def flock(name, shoulder):
    d, m = load(name + "_flying_flock")
    for t, part in enumerate(("body", "wing_l", "wing_r")):
        o = ark([0, 0, 0] if t == 0 else [shoulder[0], shoulder[1] * (1 if t == 1 else -1), shoulder[2]], float)
        keep = d["tag"] == t
        ix = np.cumsum(keep) - 1
        f = d["f"][keep[d["f"]].all(1)]
        save(f"{name}_{part}", d["v"][keep] - o, d["n"][keep], d["uv"][keep], ix[f], d["m"][keep[d["f"]].all(1)], m["mats"], m["tex"])


if __name__ == "__main__":
    flock(sys.argv[2], dict(gannet=(0.06, 0.08, 0.035), kittiwake=(0.03, 0.045, 0.03))[sys.argv[2]])

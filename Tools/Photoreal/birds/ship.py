"""Workshop results -> Data/Photoreal/Animals. Static birds and fish as glb straight away; for the skinned ones it writes the textures and a job for assemble.py.

    python3 ship.py static [name ...] | skinned [name ...]        then: bl.py --cpu assemble.py -- Data/Photoreal/_cache/birds/fbx_job.json
"""
import json
import os
import sys

import cv2
import numpy as np

import glb
from ship_names import STATIC, SKINNED

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
C, OUT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "birds"), os.path.join(ROOT, "Data", "Photoreal", "Animals")
def textures(src, dst, n):
    for k in ("_BaseColor", "_Normal", "_ORM", "_Trans"):
        if not os.path.exists(src + k + ".png"):                          # a head has no light shining through it
            continue
        im = cv2.imread(src + k + ".png", cv2.IMREAD_UNCHANGED)
        m = n if k in ("_BaseColor", "_Normal") else n // 2
        if im.shape[0] > m:
            im = cv2.resize(im, (m, m), interpolation=cv2.INTER_AREA)
        cv2.imwrite(dst + k + ".png", im, [cv2.IMWRITE_PNG_COMPRESSION, 6])
        print(os.path.basename(dst + k), im.shape, round(os.path.getsize(dst + k + ".png") / 1e6, 1), "MB", flush=True)


def main():
    what, names = sys.argv[1], sys.argv[2:]
    os.makedirs(OUT, exist_ok=True)
    if what == "static":
        j = os.path.join(C, "origin.json")
        org = json.load(open(j)) if os.path.exists(j) else {}
        for n in names or STATIC:
            f, size = STATIC[n]
            if os.path.exists(os.path.join(C, n + ".npz")):
                src = os.path.join(C, n + ".npz")
                if n in org:                                             # over its feet
                    z = dict(np.load(src))
                    z["v"] = z["v"] - np.array([org[n], 0, 0], np.float32)
                    src = os.path.join(C, "zz_ship.npz")
                    np.savez(src, **z)
                glb.write(src, os.path.join(OUT, f + ".glb"), size=size)
            else:
                print("missing", n)
        return
    job = []
    for n in names or SKINNED:
        f, size = SKINNED[n]
        if not os.path.exists(os.path.join(C, n + ".npz")):
            print("missing", n)
            continue
        tex = [os.path.join(OUT, "T_" + f + s) for s in ("", "_Head")][:len(json.loads(str(np.load(os.path.join(C, n + ".npz"))["meta"]))["tex"])]
        for s, t in zip(("", "_head"), tex):
            textures(os.path.join(C, n + s), t, size if not s else 2048)
        for i, s in enumerate(("", "_lod1", "_lod2")):
            job.append(dict(out=os.path.join(OUT, f"SK_{f}_LOD{i}.fbx"), parts=[dict(npz=os.path.join(C, n + s + ".npz"), name="SK_" + f, tex=tex)], rig=True))
    json.dump(job, open(os.path.join(C, "fbx_job.json"), "w"))


main()

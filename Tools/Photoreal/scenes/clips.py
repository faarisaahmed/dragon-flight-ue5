"""More of the game's own clips (Data/People/Anims) as parent-space bone matrices, in the form of _cache/outfits/clips.npz (outfits/bodies.py --clips has the first 21).
bl.py --cpu scenes/clips.py      -> _cache/scenes/clips.npz"""
import os
import sys
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
WANT = ("work_coil idle_b idle_c idle_wait idle_old idle_pole eat sleep look_scan point_shout walk_amble walk_slow_b walk_c walk_m guard_net drag heave "
        "fidget_look fidget_belt fidget_scratch fidget_f_scratch fidget_f_stretch kneel_down").split()


def main():
    C = types.ModuleType("crit_render")                                            # its file runs main() when imported: load it without that last line
    C.__file__ = os.path.join(ROOT, "Tools", "People", "crit_render.py"); sys.path.insert(0, os.path.dirname(C.__file__))
    src = open(C.__file__).read(); exec(compile(src[:src.rindex("main()")], C.__file__, "exec"), C.__dict__)
    ref = C.ref_rest(); names = list(ref); d = dict(bones=np.array(names), ref_pelvis=np.array(ref["pelvis"].translation))
    for n in WANT:
        c = C.clip_samples(n)
        d[n] = np.array([[np.array(f[b]) if b in f else np.array(ref[b]) for b in names] for f in c["frames"]], np.float32); print("[clips]", n, d[n].shape, flush=True)
    out = os.path.join(ROOT, "Data", "Photoreal", "_cache", "scenes"); os.makedirs(out, exist_ok=True); np.savez_compressed(os.path.join(out, "clips.npz"), **d)


main()

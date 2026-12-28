"""Review pictures of several dressed people inside ONE gpu slot.

  python3 Tools/Photoreal/bl.py Tools/Photoreal/outfits/shots.py -- <id>... [--clip idle0] [--light overcast] [--args "studio args"]
"""
import os
import runpy
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(P))
a = sys.argv[sys.argv.index("--") + 1:]


def opt(n, d):
    global a
    if n in a:
        i = a.index(n); v = a[i + 1]; a = a[:i] + a[i + 2:]
        return v
    return d


clip, light, extra = opt("--clip", "idle0"), opt("--light", "overcast"), opt("--args", "")
for cid in a:
    sys.argv = ["x", "--", "--in", os.path.join(ROOT, "Data/Photoreal/_cache/outfits/preview", f"{cid}_{clip}.glb"), "--out", os.path.join(ROOT, "Data/Photoreal/_review/outfits", f"{cid.split('_', 1)[1]}_{clip}_full"),
                "--light", light, "--ground", "turf", *extra.split(), "--shots", ""]
    try:
        runpy.run_path(os.path.join(P, "studio.py"), run_name="__main__")
        print("[shots]", cid, flush=True)
    except (Exception, SystemExit) as e:
        traceback.print_exc(); print("[shots] FAILED", cid, e, flush=True)

"""Runs the scan-built birds and fish.

    python3 scanmain.py prep|paint|all <name>...      python3 scanmain.py look <name> <out.jpg> az el x y z size [...]     (centimetres)
"""
import os
import subprocess
import sys

import numpy as np

import scanfish  # noqa: F401  registers the fish
import scanmore  # noqa: F401  gannet, sea eagle, rows and nests
import photobirds  # noqa: F401,E402  birds from profile photographs: take the place of the gull-made kittiwake and gannet, the raven mount and the duck
import nest  # noqa: F401,E402  the nest, stem by stem
from scanbirds import CM, PAINT, PREP, retopo_cmd
from scanlib import W, views


# =================================================================================================================== driver
def scan_cloud(n, count=4_000_000):
    s = PREP[n]()
    return s, s.cloud(count)


def main():
    what, names = sys.argv[1], sys.argv[2:]
    if what == "look":
        _, cl = scan_cloud(names[0], 5_000_000)
        a = list(map(float, names[2:]))
        views(cl, names[1], shots=[(a[i], a[i + 1], (np.array(a[i + 2:i + 5]) * CM, a[i + 5] * CM) + ((a[6] * CM,) if False else ())) for i in range(0, len(a), 6)], size=700, grid=a[5] / 10 * CM, shade=0.35)
        return
    for n in names:
        if what in ("prep", "all", "hi"):
            s = PREP[n]()
            np.savez(os.path.join(W, n + "_hi.npz"), V=s.V.astype(np.float32), F=s.F.astype(np.int32), **({"soft": s.soft} if hasattr(s, "soft") else {}))
            print("[prep]", n, len(s.F), "tris", s.V.min(0).round(3), s.V.max(0).round(3), flush=True)
            if hasattr(s, "lo"):                                         # a loft is its own game mesh
                np.savez(os.path.join(W, n + "_lo.npz"), **s.lo)
            elif what != "hi":                                           # "hi": the retopo job is queued by hand (no job may wait for a slot while it holds one)
                subprocess.run(retopo_cmd(n), check=True)
        if what in ("paint", "all"):
            PAINT[n]()


if __name__ == "__main__":
    main()

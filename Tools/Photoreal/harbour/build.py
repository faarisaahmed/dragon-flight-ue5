"""Harbour, boats, camp and yard pieces.   bl.py --cmd python3 harbour/build.py name [name ...] | all | village | hunt | dress"""
import importlib
import sys
import time
import traceback
import zlib

import numpy as np

import hb as H

REG = {}
D = H.os.path.join(H.st.PR, "_cache", "harbour", "draft")
for m in ("pieces_boats", "pieces_harbour", "pieces_camp", "pieces_dress"):
    try:
        REG.update(importlib.import_module(m).REG)
    except ModuleNotFoundError as e:
        if e.name != m:
            raise
if __name__ == "__main__":
    want, draft = [], "--draft" in sys.argv                                    # --draft: into the cache, for quick.py
    sys.argv = [a for a in sys.argv if a != "--draft"]
    for a in sys.argv[1:]:
        want += list(REG) if a == "all" else [k for k, v in REG.items() if v[1] == a] or [a]
    bad = []
    for n in want:
        t = time.time()
        fn, kind = REG[n]
        try:
            g = fn(np.random.default_rng(zlib.crc32(n.encode())))
            H.write(n, g, D if draft else H.HUNT if kind == "hunt" else H.VIL)
        except Exception:                                                      # the others still get made; the exit code tells
            traceback.print_exc(); print(f"[hb] FAILED {n}", flush=True); bad.append(n)
        print(f"     {time.time() - t:.0f} s", flush=True)
    sys.exit(1 if bad else 0)

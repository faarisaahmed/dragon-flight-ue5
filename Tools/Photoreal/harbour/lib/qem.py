"""Fewer triangles where the shape does not need them: see qem.c. thin(geo, {slot: share to keep})"""
import ctypes
import os
import subprocess
import numpy as np
import st

HERE = os.path.dirname(os.path.abspath(__file__))
_L = None


def _lib():
    global _L
    if _L is None:
        so, c = os.path.join(st.PR, "_cache", "harbour", "qem.so"), os.path.join(HERE, "qem.c")
        if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(c):
            t = so + f".{os.getpid()}"
            sdk = [q for q in (f"/Library/Developer/CommandLineTools/SDKs/MacOSX{v}.sdk" for v in ("13.3", "26.5", "")) if os.path.exists(q)]      # the newest SDK may be newer than the linker
            for q in sdk + [None]:
                if subprocess.run(["cc", "-O3", "-shared", "-fPIC", *(["-isysroot", q] if q else []), "-o", t, c, "-lm"], capture_output=True).returncode == 0:
                    break
            os.replace(t, so)
        _L = ctypes.CDLL(so)
        _L.qem.restype = ctypes.c_long
        _L.qem.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_long, ctypes.c_long, ctypes.c_double]
    return _L


def thin(g, keep, uvw=.30, colw=.035, maxerr=3e-7):
    """keep: {slot: share of its triangles to aim for}. maxerr: area times squared distance (m4) at which it stops anyhow."""
    for m, k in keep.items():
        if m not in g.p or k >= 1:
            continue
        p, n, uv, c, t, u1 = g.merged(m)
        X = np.ascontiguousarray(np.column_stack([p, uv * st.tile(m) * uvw, c * colw]), np.float64)
        T = np.ascontiguousarray(t, np.int32).copy()
        q = _lib().qem(X.ctypes.data, len(X), T.ctypes.data, len(T), int(len(T) * k), maxerr)
        T = T[:q].astype(np.int64)
        u = np.unique(T)
        r = np.zeros(len(p), np.int64); r[u] = np.arange(len(u))
        g.p[m] = [(p[u], n[u], uv[u], c[u], r[T], None if u1 is None else u1[u])]
    return g

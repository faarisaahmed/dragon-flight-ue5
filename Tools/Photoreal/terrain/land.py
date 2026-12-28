"""numpy face of land.c"""
import ctypes as ct
import os
import subprocess

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
_so = os.path.join(HERE, "..", "..", "..", "Data", "Photoreal", "_cache", "terrain", "land.dylib")
_c = os.path.join(HERE, "land.c")
if not os.path.exists(_so) or os.path.getmtime(_so) < os.path.getmtime(_c):
    os.makedirs(os.path.dirname(_so), exist_ok=True)
    subprocess.check_call(["clang", "-O3", "-ffast-math", "-shared", "-o", _so + f".{os.getpid()}", _c])
    os.replace(_so + f".{os.getpid()}", _so)
L = ct.CDLL(_so)
f, i, u, h16 = (np.ctypeslib.ndpointer(t, flags="C") for t in (np.float32, np.int32, np.uint8, np.int16))
I, F = ct.c_int32, ct.c_float
L.flood.argtypes = [f, u, I, I, f, i, i]; L.flood.restype = I
L.accumulate.argtypes = [i, u, I, ct.c_void_p, f, i]; L.accumulate.restype = I
L.breach.argtypes = [f, i, i, I, u, u, f, F]
L.spl.argtypes = [f, i, i, I, u, I, f, f, F, F, F]
L.talus.argtypes = [f, f, f, f, I, I, F, I, F]
L.sample.argtypes = [h16, I, I, f, f, I, f]


class DP(ct.Structure):
    _fields_ = [(k, F) for k in ("inertia", "cap", "minslope", "erode", "depo", "evap", "grav")] + [("radius", I), ("life", I)]


L.droplets.argtypes = [f, f, f, u, I, I, F, ct.c_int64, ct.c_uint32, ct.POINTER(DP)]
A = lambda x, t=np.float32: np.ascontiguousarray(x, dtype=t)  # noqa: E731


def drainage(h, sea):
    """-> filled, receivers, catchment (cells), topo order (upstream first)"""
    nj, ni = h.shape
    h, s = A(h), A(sea, np.uint8)
    fill, rec, o = np.empty_like(h), np.empty(h.size, np.int32), np.empty(h.size, np.int32)
    L.flood(h, s, nj, ni, fill, rec, o)
    acc, topo = np.empty(h.size, np.float32), np.empty(h.size, np.int32)
    n = L.accumulate(rec, s, h.size, None, acc, topo)
    return fill, rec, acc.reshape(h.shape), topo[:n].copy()


def breach(h, rec, topo, sea, keep, w, eps=0.01):
    h = A(h).copy()
    L.breach(h, rec, topo, len(topo), A(sea, np.uint8), A(keep, np.uint8), A(w), eps)
    return h


def spl(h, rec, topo, sea, acc, K, m, cell, dt):
    h = A(h).copy()
    L.spl(h, rec, topo, len(topo), A(sea, np.uint8), h.shape[1], A(acc), A(K), m, cell, dt)
    return h


def talus(h, tanmax, w, cell, iters=20, rate=0.25, loose=None):
    h = A(h).copy()
    loose = np.zeros_like(h) if loose is None else A(loose).copy()
    L.talus(h, loose, A(np.broadcast_to(tanmax, h.shape)), A(w), *h.shape, cell, iters, rate)
    return h, loose


def droplets(h, soft, sea, cell, count, seed=1, inertia=0.05, cap=5.0, minslope=0.01, erode=0.25, depo=0.15, evap=0.02, grav=0.5, radius=2, life=70):
    h = A(h).copy()
    sed = np.zeros_like(h)
    L.droplets(h, sed, A(soft), A(sea, np.uint8), *h.shape, cell, int(count), seed, ct.byref(DP(inertia, cap, minslope, erode, depo, evap, grav, radius, life)))
    return h, sed


def sample(q, y, x):
    out = np.empty(y.size, np.float32)
    L.sample(q, q.shape[0], q.shape[1], A(y).ravel(), A(x).ravel(), y.size, out)
    return out.reshape(y.shape)


L.quilt.argtypes = [f, I, I, I, I, f, I, I, ct.c_uint32, F, F, F]


def quilt(src, n, cells, seed, maxrot=3.14159, sharp=6.0, hk=6.0, nc=3, hc=9):
    out = np.empty((n, n, src.shape[2]), np.float32)
    s = A(src)
    L.quilt(s, s.shape[0], s.shape[2], nc, hc, out, n, cells, seed, maxrot, sharp, hk)
    return out


L.spl_strata.argtypes = [f, i, i, I, u, I, f, f, f, f, I, F, F, F, F]
L.eikonal.argtypes = [f, f, u, I, I, F, I]


def spl_strata(h, rec, topo, sea, acc, K, tilt, ktab, z0, m, cell, dt):
    h = A(h).copy()
    L.spl_strata(h, rec, topo, len(topo), A(sea, np.uint8), h.shape[1], A(acc), A(K), A(tilt), A(ktab), len(ktab), z0, m, cell, dt)
    return h


def eikonal(G, m, block, cell, rounds=3):
    G = A(G).copy()
    L.eikonal(G, A(m), A(block, np.uint8), *G.shape, cell, rounds)
    return G

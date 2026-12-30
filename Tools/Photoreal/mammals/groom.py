"""Guide hairs: rows of position, direction, length and lift, blended over a surface."""
import numpy as np
from numba import njit, prange
from sd import nrm


class Guides:
    """rows (pos, dir, length mm, lift deg), mirrored; inverse-distance blended"""
    def __init__(s, rows, power=5.):
        R = []
        for p, d, *k in rows:
            p, d = np.array(p, float), nrm(np.array(d, float)); R.append((*p, *d, *k))
            if abs(p[1]) > 1e-6: R.append((p[0], -p[1], p[2], d[0], -d[1], d[2], *k))
        s.a = np.array(R); s.pw = power
    def __call__(s, P): D, r = _guide(np.ascontiguousarray(P, 'f8'), s.a, s.pw); return nrm(D), r


@njit(parallel=True, fastmath=True, cache=True)
def _guide(P, A, pw):
    k = A.shape[1] - 6; D = np.zeros((len(P), 3)); R = np.zeros((len(P), k))
    for i in prange(len(P)):
        t = 0.
        for j in range(len(A)):
            d = (P[i, 0] - A[j, 0]) ** 2 + (P[i, 1] - A[j, 1]) ** 2 + (P[i, 2] - A[j, 2]) ** 2; w = (d + 1e-6) ** (-pw / 2); t += w
            for c in range(3): D[i, c] += w * A[j, 3 + c]
            for c in range(k): R[i, c] += w * A[j, 6 + c]
        for c in range(k): R[i, c] /= t
    return D, R

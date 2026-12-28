"""Things that hang, drape and fall: nets, cloth, hides, ropes. A thin wrapper round sim.c (position-based dynamics), built on first use."""
import ctypes
import os
import subprocess

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
CACHE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "harbour")
os.makedirs(CACHE, exist_ok=True)
_l = None


def lib():
    global _l
    if _l is None:
        s, o = os.path.join(HERE, "sim.c"), os.path.join(CACHE, "sim.dylib")
        if not os.path.exists(o) or os.path.getmtime(o) < os.path.getmtime(s):
            subprocess.check_call(["clang", "-O3", "-ffast-math", "-mcpu=apple-m1", "-shared", "-o", o + ".tmp", s])
            os.replace(o + ".tmp", o)
        _l = ctypes.CDLL(o)
    return _l


class Sim:
    def __init__(self, thick=0.0, pad=.004, mu_ground=.7):
        self.x, self.w, self.c, self.r, self.a, self.u, self.f = [], [], [], [], [], [], []
        self.n, self.caps, self.boxes, self.H = 0, [], [], (0, 0, 0, 0, 1, np.zeros(1, "f4"))
        self.thick, self.pad, self.muG = thick, pad, mu_ground
        self.flat(0.0)

    def flat(self, z):
        self.H = (2, 2, -500.0, -500.0, 1000.0, np.full(4, z, "f4"))

    def field(self, fn, x0, x1, y0, y1, h=.03):
        """fn(P (..., 2)) -> z"""
        xs, ys = np.arange(x0, x1 + h, h), np.arange(y0, y1 + h, h)
        q = np.stack(np.meshgrid(xs, ys, indexing="ij"), -1)
        self.H = (len(xs), len(ys), x0, y0, h, np.ascontiguousarray(fn(q), "f4"))

    def nodes(self, p, mass=1.0, fixed=None):
        p = np.asarray(p, float).reshape(-1, 3)
        w = np.broadcast_to(1.0 / np.asarray(mass, float), (len(p),)).copy()
        if fixed is not None:
            w[fixed] = 0
        self.x.append(p.copy()); self.w.append(w); self.f.append(np.zeros_like(p))
        o = self.n
        self.n += len(p)
        return o

    def link(self, i, j, rest, comp=0.0, pull=False):
        i, j = np.ravel(i), np.ravel(j)
        self.c.append(np.stack([i, j], 1))
        self.r.append(np.broadcast_to(np.asarray(rest, float).ravel() if np.ndim(rest) else rest, (len(i),)).copy())
        self.a.append(np.full(len(i), float(comp))); self.u.append(np.full(len(i), pull, "u1"))

    def cap(self, a, b, r, mu=.6):
        self.caps.append([*a, *b, r, mu])

    def box(self, c, half, yaw=0.0, mu=.6):
        self.boxes.append([*c, yaw, *half, mu])

    def cloth(self, P, comp=1e-7, shear=3e-6, bend=1e-4, mass=1.0, fixed=None, rest=None):
        """P (nu, nv, 3) -> first node index. Rest lengths from rest (or P)."""
        nu, nv = P.shape[:2]
        R = (P if rest is None else rest).reshape(-1, 3)
        o = self.nodes(P, mass, fixed)
        k = np.arange(nu * nv).reshape(nu, nv)

        def L(i, j, c):
            i, j = i.ravel(), j.ravel()
            self.link(i + o, j + o, np.linalg.norm(R[i] - R[j], axis=1), c)
        L(k[1:], k[:-1], comp); L(k[:, 1:], k[:, :-1], comp)
        L(k[1:, 1:], k[:-1, :-1], shear); L(k[1:, :-1], k[:-1, 1:], shear)
        if bend is not None:
            L(k[2:], k[:-2], bend); L(k[:, 2:], k[:, :-2], bend)
        return o

    def rope(self, pts, bend=2e-5, mass=1.0, fixed=None, comp=0.0):
        P = np.asarray(pts, float)
        o = self.nodes(P, mass, fixed)
        i = np.arange(len(P))
        d = lambda k: np.linalg.norm(P[k:] - P[:-k], axis=1)  # noqa: E731
        self.link(i[1:] + o, i[:-1] + o, d(1), comp)
        if bend is not None:
            seg = d(1)
            self.link(i[2:] + o, i[:-2] + o, seg[1:] + seg[:-1], bend)
        return o

    def run(self, steps=200, sub=16, dt=1 / 60, damp=1.5, grav=9.81, seed=1):
        if isinstance(self.x, list):
            self.x, self.w, self.f = np.concatenate(self.x), np.concatenate(self.w), np.concatenate(self.f)
            self.c, self.r, self.a, self.u = np.concatenate(self.c).astype("i4"), np.concatenate(self.r), np.concatenate(self.a), np.concatenate(self.u)
            self.v = np.zeros_like(self.x)
        cap, box = np.array(self.caps, float).reshape(-1, 8), np.array(self.boxes, float).reshape(-1, 8)
        d, i = ctypes.c_double, ctypes.c_int
        p = lambda a, t=ctypes.c_double: a.ctypes.data_as(ctypes.POINTER(t))  # noqa: E731
        self.x, self.v, self.c = np.ascontiguousarray(self.x), np.ascontiguousarray(self.v), np.ascontiguousarray(self.c)
        gx, gy, x0, y0, h, H = self.H
        H = np.ascontiguousarray(H, "f4")
        lib().pbd(i(self.n), p(self.x), p(self.v), p(self.w), i(len(self.c)), p(self.c, i), p(self.r), p(self.a), p(self.u, ctypes.c_ubyte), i(len(cap)), p(cap), i(len(box)), p(box),
                  i(gx), i(gy), d(x0), d(y0), d(h), p(H, ctypes.c_float), d(self.muG), d(self.pad), d(self.thick), i(steps), i(sub), d(dt), d(damp), d(grav), p(np.ascontiguousarray(self.f)), i(seed))
        return self.x


# ------------------------------------------------------------------------------------------------ knotted nets
class Net:
    """Diamond mesh of nw columns and nh rows of knots; bar: knot to knot. Knot (i, j) sits at x = (i + j % 2 / 2) * across."""

    def __init__(self, nw, nh, bar, wrap=False):
        self.nw, self.nh, self.bar = nw, nh, bar
        i, j = np.meshgrid(np.arange(nw), np.arange(nh), indexing="ij")
        k = i * nh + j
        E = []
        for d in (0, 1):                                                   # each knot joins two in the row below
            i2 = i + (j % 2) - 1 + d
            ok = (j < nh - 1) & (i2 >= 0) & (i2 < nw)
            E.append(np.stack([k[ok], i2[ok] * nh + j[ok] + 1], 1))
        self.E = np.concatenate(E)
        self.k = k

    def lay(self, fn, open_=.55):
        """fn(U, V) -> points; U = distance along the head line (the mesh pulled to share open_), V = distance down."""
        a = 2 * self.bar * open_
        b = self.bar * np.sqrt(1 - open_ ** 2)
        i, j = np.meshgrid(np.arange(self.nw), np.arange(self.nh), indexing="ij")
        return fn((i + (j % 2) * .5) * a, j * b).reshape(-1, 3)

    def put(self, s, P, fixed=None, mass=1.0, comp=0.0):
        self.o = s.nodes(P, mass, fixed)
        s.link(self.E[:, 0] + self.o, self.E[:, 1] + self.o, self.bar, comp, True)
        return self.o

"""Looks for holes in an exported house without a renderer.   python3 holes.py name ...   (runs on the .glb, z-buffers of the harbour rasteriser)
 leak     rays from the middle of the room upwards and sideways that reach the sky (door side excluded): counts them, with where they get out
 backs    share of pixels, from 24 directions outside, whose nearest surface is a one-sided face seen from behind = an inside seen from outside"""
import ctypes
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quick as Q  # noqa: E402

ROOM = dict(blackhouse_a=[(0, 3, 1.5), (0, -3, 1.5), (0, 0, 1.5)], bothy_a=[(-.5, 0, 1.2), (.6, .4, 1.2)], bothy_b=[(-.5, 0, 1.2), (.6, .4, 1.2)], naust_a=[(-2, 0, 1.3), (0, .8, 1.3)],
            naust_b=[(-3, 0, 1.4), (0, 1.2, 1.4), (-1, -1.2, 1.4)], turfhouse_a=[(0, 0, 1.5), (0, 4, 1.5), (0, -4, 1.5)], turfhouse_b=[(0, 0, 1.5), (0, 6, 1.5), (0, -6, 1.5)],
            turf_a=[(-2, 0, 1.5), (1, 0, 1.5)], blackhouse_b=[(0, 3, 1.5), (0, -3, 1.5)], turf_b=[(-2, 0, 1.5), (-2, -5, 1.5), (-2, 5, 1.5)])


def geom(name):
    J, pr, _ = Q.load(name)
    P, T, two, o = [], [], [], 0
    for _, m, p, n, uv, c, t in pr:
        if m["name"].startswith("pl_"):                       # grass does not close a hole
            continue
        P.append(p); T.append(t + o); two.append(np.full(len(t), bool(m.get("doubleSided")))); o += len(p)
    return np.concatenate(P).astype("f4"), np.concatenate(T).astype("i4"), np.concatenate(two)


def cube(P, T, eye, W=512):
    """six 90 degree views from eye -> directions that hit nothing"""
    r = []
    for f, u in (((1, 0, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)), ((0, -1, 0), (0, 0, 1)), ((0, 0, 1), (0, 1, 0))):
        f, u = np.array(f, float), np.array(u, float); s = np.cross(f, u)
        q = P - np.array(eye, "f4"); z = q @ f
        zz = np.where(z > .01, z, 1)
        S = np.stack([W / 2 + q @ s / zz * W / 2, W / 2 - q @ u / zz * W / 2, np.where(z > .01, 1 / zz, -1), 0 * z], 1).astype("f4"); S = np.ascontiguousarray(S)
        Z, I, B = np.zeros(W * W, "f4"), np.full(W * W, -1, "i4"), np.zeros((W * W, 2), "f4")
        Q.L.vis(Q.p(S), Q.p(T), len(T), W, W, Q.p(Z), Q.p(I), Q.p(B), 0)
        k = np.nonzero(I < 0)[0]
        x, y = (k % W + .5 - W / 2) / (W / 2), -(k // W + .5 - W / 2) / (W / 2)
        d = f + x[:, None] * s + y[:, None] * u
        r.append(d / np.linalg.norm(d, axis=1, keepdims=True))
    return np.concatenate(r)


def backs(P, T, two, W=900):
    lo, hi = P.min(0), P.max(0); c, R = (lo + hi) / 2, np.linalg.norm(hi - lo) / 2
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    bad = tot = 0; wh = []
    for k in range(24):
        a, e = k * 2.39996, np.radians(6 + 60 * (k / 24) ** 1.5)
        d = np.array([np.cos(a) * np.cos(e), np.sin(a) * np.cos(e), np.sin(e)]); s = np.cross([0, 0, 1], d); s /= np.linalg.norm(s); u = np.cross(d, s)
        q = P - c
        S = np.ascontiguousarray(np.stack([q @ s / R * W / 2 + W / 2, W / 2 - q @ u / R * W / 2, q @ d + 3 * R, 0 * q[:, 0]], 1).astype("f4"))
        Z, I, B = np.zeros(W * W, "f4"), np.full(W * W, -1, "i4"), np.zeros((W * W, 2), "f4")
        Q.L.vis(Q.p(S), Q.p(T), len(T), W, W, Q.p(Z), Q.p(I), Q.p(B), 0)
        i = I[I >= 0]
        b = (n[i] @ d < 0) & ~two[i]
        tot += len(i); bad += b.sum()
        wh.append(P[T[i[b], 0]])
    wh = np.concatenate(wh)
    top = []
    if len(wh):
        v, m = np.unique((wh / .5).round().astype(int), axis=0, return_counts=True)
        top = [((v[j] * .5).tolist(), int(m[j])) for j in np.argsort(-m)[:4]]
    return bad / max(tot, 1), top


if __name__ == "__main__":
    for name in sys.argv[1:]:
        P, T, two = geom(name)
        out = []
        for e in ROOM.get(name, []):
            d = cube(P, T, e)
            d = d[(d[:, 2] > .02) & ~((d[:, 0] > .35) & (d[:, 2] < .35))] if len(d) else d    # ground and the open or door side (+x) do not count
            out.append((e, len(d), [] if not len(d) else np.unique(d.round(1), axis=0)[:4].tolist()))
        b, w = backs(P, T, two)
        print(name, "backs %.3f %%" % (b * 100), w, "| leaks", out, flush=True)
